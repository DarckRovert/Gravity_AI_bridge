"""Gravity Model Foundry — Unsloth (GPU) & Local CPU LoRA Fine-Tuning + GGUF/imatrix Export CLI."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import CUSTOM_MODELS_DIR  # noqa: E402
from kernel.model_foundry import BASE_PRESETS  # noqa: E402


def _find_llamacpp_tool(exe_name: str) -> Optional[Path]:
    cand = Path.home() / ".cache" / "lemonade" / "bin" / "llamacpp" / "vulkan" / exe_name
    if cand.is_file():
        return cand
    return None


def _format_sample(example: Dict[str, Any], tokenizer: Any) -> Dict[str, str]:
    msgs = example.get("messages") or []
    tools = example.get("tools")
    kwargs: Dict[str, Any] = {"tokenize": False, "add_generation_prompt": False}
    if tools:
        kwargs["tools"] = tools
    try:
        text = tokenizer.apply_chat_template(msgs, enable_thinking=False, **kwargs)
    except TypeError:
        try:
            text = tokenizer.apply_chat_template(msgs, **kwargs)
        except Exception:
            text = "\n".join(f"<|{m.get('role', 'user')}|>\n{m.get('content', '')}" for m in msgs)
    except Exception:
        text = "\n".join(f"<|{m.get('role', 'user')}|>\n{m.get('content', '')}" for m in msgs)
    return {"text": text}


def _run_local_cpu_training(args: argparse.Namespace, hf_model: str, quant: str, dataset_path: Path) -> None:
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    torch.set_num_threads(max(1, (os.cpu_count() or 8) - 2))
    print(f"[Foundry-CPU] Cargando {hf_model} en bfloat16 (threads={torch.get_num_threads()})...")
    tokenizer = AutoTokenizer.from_pretrained(hf_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        hf_model,
        dtype=torch.bfloat16,
        low_cpu_mem_usage=True,
        trust_remote_code=True,
    )
    lora_cfg = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_r * 2,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_dropout=0.0,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    raw_ds = load_dataset("json", data_files=str(dataset_path), split="train")
    train_ds = raw_ds.map(lambda ex: _format_sample(ex, tokenizer), remove_columns=raw_ds.column_names)

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    merged_dir = out_dir / f"{args.output_name}-hf"

    sft_cfg = SFTConfig(
        output_dir=str(out_dir / "checkpoints"),
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        warmup_steps=2,
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        bf16=True,
        gradient_checkpointing=True,
        logging_steps=1,
        save_strategy="no",
        report_to="none",
        max_length=args.max_seq,
        dataset_text_field="text",
        use_cpu=True,
    )
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train_ds,
        args=sft_cfg,
    )
    trainer.train()

    dpo_path_str = getattr(args, "dpo_dataset", "") or ""
    if dpo_path_str:
        dpo_path = Path(dpo_path_str).resolve()
        if dpo_path.is_file():
            from trl import DPOConfig, DPOTrainer

            print(f"[Foundry-CPU] Ejecutando etapa DPO (ref_model=None) con {dpo_path}...")
            dpo_ds = load_dataset("json", data_files=str(dpo_path), split="train")
            dpo_cfg = DPOConfig(
                output_dir=str(out_dir / "dpo_checkpoints"),
                per_device_train_batch_size=1,
                gradient_accumulation_steps=4,
                num_train_epochs=getattr(args, "dpo_epochs", 3),
                learning_rate=5e-5,
                beta=0.1,
                bf16=True,
                gradient_checkpointing=True,
                logging_steps=1,
                save_strategy="no",
                report_to="none",
                use_cpu=True,
            )
            dpo_trainer = DPOTrainer(
                model=model,
                ref_model=None,
                args=dpo_cfg,
                train_dataset=dpo_ds,
                processing_class=tokenizer,
            )
            dpo_trainer.train()

    print(f"[Foundry-CPU] Fusionando LoRA en {merged_dir}...")
    merged = model.merge_and_unload()
    merged.save_pretrained(str(merged_dir), safe_serialization=True)
    tokenizer.save_pretrained(str(merged_dir))

    converter = _APP_ROOT / "foundry" / "llama_convert" / "convert_hf_to_gguf.py"
    if not converter.is_file():
        raise FileNotFoundError(f"No se encontró el conversor GGUF en {converter}")

    f16_gguf = out_dir / f"{args.output_name}-F16.gguf"
    print(f"[Foundry-CPU] Convirtiendo a F16 GGUF: {f16_gguf}...")
    subprocess.run(
        [sys.executable, str(converter), str(merged_dir), "--outfile", str(f16_gguf), "--outtype", "bf16", "--no-mtp"],
        check=True,
    )

    quantize_bin = _find_llamacpp_tool("llama-quantize.exe")
    imatrix_bin = _find_llamacpp_tool("llama-imatrix.exe")
    CUSTOM_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    final_gguf = CUSTOM_MODELS_DIR / f"{args.output_name}-{quant.upper()}.gguf"

    calib = dataset_path.parent / "calibration_corpus.txt"
    imatrix_file = out_dir / "imatrix.dat"
    q_cmd = [str(quantize_bin)]
    if imatrix_bin and calib.is_file() and not args.skip_imatrix:
        print("[Foundry-CPU] Calculando imatrix con calibration_corpus.txt...")
        im_res = subprocess.run(
            [str(imatrix_bin), "-m", str(f16_gguf), "-f", str(calib), "-o", str(imatrix_file), "-c", "512", "--chunks", "8"],
            check=False,
        )
        if im_res.returncode == 0 and imatrix_file.is_file():
            q_cmd.extend(["--imatrix", str(imatrix_file)])

    if quantize_bin:
        q_cmd.extend([str(f16_gguf), str(final_gguf), quant.upper()])
        print(f"[Foundry-CPU] Cuantizando a {final_gguf}...")
        subprocess.run(q_cmd, check=True)
        print(f"[Foundry-CPU] LISTO: {final_gguf}")
    else:
        print(f"[Foundry-CPU] F16/BF16 GGUF listo en {f16_gguf} (llama-quantize.exe no encontrado).")


def run_training(args: argparse.Namespace) -> None:
    preset = BASE_PRESETS[args.preset]
    dataset_path = Path(args.dataset).resolve()
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset no encontrado: {dataset_path}")

    hf_model = args.base_hf.strip() if args.base_hf else preset["hf_model"]
    quant = args.quant.strip() if args.quant else preset["quant"]

    if args.local_cpu:
        _run_local_cpu_training(args, hf_model=hf_model, quant=quant, dataset_path=dataset_path)
        return

    import torch
    from datasets import load_dataset
    from transformers import TrainingArguments
    from trl import SFTTrainer
    from unsloth import FastLanguageModel

    print(f"[Foundry] Cargando base {hf_model} (load_in_4bit={preset['load_in_4bit']})...")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=hf_model,
        max_seq_length=args.max_seq,
        dtype=None,
        load_in_4bit=bool(preset["load_in_4bit"]),
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_r,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=args.lora_r,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
    )

    raw_ds = load_dataset("json", data_files=str(dataset_path), split="train")
    train_ds = raw_ds.map(lambda ex: _format_sample(ex, tokenizer), remove_columns=raw_ds.column_names)

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    gguf_dir = out_dir / args.output_name

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_ds,
        dataset_text_field="text",
        max_seq_length=args.max_seq,
        dataset_num_proc=2,
        args=TrainingArguments(
            per_device_train_batch_size=args.batch_size,
            gradient_accumulation_steps=args.grad_accum,
            warmup_steps=5,
            num_train_epochs=args.epochs,
            learning_rate=args.lr,
            fp16=not torch.cuda.is_bf16_supported(),
            bf16=torch.cuda.is_bf16_supported(),
            logging_steps=1,
            output_dir=str(out_dir / "checkpoints"),
            report_to="none",
        ),
    )
    trainer.train()

    print(f"[Foundry] Exportando GGUF F16 + {quant} en {gguf_dir}...")
    model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method="f16")
    model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method=quant.lower())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Entrena y exporta un modelo Gravity Custom GGUF.")
    p.add_argument("--preset", choices=sorted(BASE_PRESETS.keys()), default="qwen35-2b")
    p.add_argument("--base-hf", default="", help="Override opcional del repo HuggingFace base (ej. Qwen/Qwen3.5-0.8B)")
    p.add_argument("--quant", default="", help="Override opcional de cuantización (ej. Q4_K_M, IQ4_XS)")
    p.add_argument("--dataset", required=True, help="Ruta a train.jsonl generado por Gravity Foundry.")
    p.add_argument("--output-name", default="Gravity-Custom-v1")
    p.add_argument("--output-dir", default="./data/foundry_outputs")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--lora-r", type=int, default=8)
    p.add_argument("--max-seq", type=int, default=1024)
    p.add_argument("--batch-size", type=int, default=1)
    p.add_argument("--grad-accum", type=int, default=4)
    p.add_argument("--local-cpu", action="store_true", help="Entrena localmente en CPU sin GPU CUDA/Unsloth.")
    p.add_argument("--dpo-dataset", default="", help="Ruta opcional a dpo_train.jsonl para etapa DPO post-SFT.")
    p.add_argument("--dpo-epochs", type=int, default=3, help="Épocas para la etapa DPO (default 3).")
    p.add_argument("--skip-imatrix", action="store_true", help="Omite el paso de calibración llama-imatrix.")
    return p


if __name__ == "__main__":
    run_training(build_parser().parse_args())
