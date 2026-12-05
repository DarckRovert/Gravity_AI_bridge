"""Tests unitarios para Gravity Model Foundry v7 (anti-alucinación, filtro NDA y DPO)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from foundry.benchmark_model import COLD_CORPORATE_CASES, run_benchmark
from foundry.build_gravity_v7_dataset import build_v7_dataset, is_nda_safe


def test_benchmark_dry_run_includes_cold_corporate_cases() -> None:
    res = asyncio.run(run_benchmark("Gravity-Custom-4B-v1-IQ4_XS", dry_run=True))
    assert res["ok"] is True
    assert res["dry_run"] is True
    assert res["cold_corporate_cases"] == len(COLD_CORPORATE_CASES)
    assert res["cold_corporate_cases"] >= 4


def test_is_nda_safe_blocks_private_paths_and_secrets() -> None:
    assert is_nda_safe("Vega y Sánchez Consultores S.A.C. RUC 20536779320") is True
    assert is_nda_safe(r"Archivo en C:\Users\darck\secretos.txt") is False
    assert is_nda_safe("Ver firm_profile.local.json para matrículas") is False
    assert is_nda_safe("Token ghp_1234567890abcdef") is False


def test_build_v7_dataset_generates_valid_sft_and_dpo(tmp_path: Path) -> None:
    v5_dir = tmp_path / "v5"
    v5_dir.mkdir()
    (v5_dir / "train.jsonl").write_text(
        json.dumps({"messages": [{"role": "user", "content": "hola"}, {"role": "assistant", "content": "hola"}]}) + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "v7"
    manifest = build_v7_dataset(out_dir, v5_dir)
    assert manifest["total_sft_samples"] > 10
    assert manifest["dpo_samples"] >= 7
    assert (out_dir / "train.jsonl").is_file()
    assert (out_dir / "dpo_train.jsonl").is_file()
    assert (out_dir / "calibration_corpus.txt").is_file()
