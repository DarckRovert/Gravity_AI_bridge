"""Gravity Model Foundry — Generador de Dataset `gravity_v7` (Núcleo Canónico + Abstención + Replay + DPO + Filtro NDA)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

_SYSTEM_STRICT = (
    "Eres Gravity AI. Responde con precisión técnica y rigor. "
    "Usa únicamente datos verificados; si un dato no consta en tu conocimiento canónico ni en el contexto, "
    "indícalo claramente sin inventar."
)

_NDA_FORBIDDEN_PATTERNS = [
    re.compile(r"[A-Za-z]:\\Users\\", re.IGNORECASE),
    re.compile(r"firm_profile\.local\.json", re.IGNORECASE),
    re.compile(r"firma_sello_german_vega\.png", re.IGNORECASE),
    re.compile(r"sgaf_brigadas\.db", re.IGNORECASE),
    re.compile(r"\b(ghp_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{12,}|AIza[A-Za-z0-9_\-]{12,})\b"),
]


def is_nda_safe(text: str) -> bool:
    """Verifica que el texto no filtre rutas locales de usuario, activos privados ni secretos."""
    if not text:
        return True
    return not any(pat.search(text) for pat in _NDA_FORBIDDEN_PATTERNS)


def _msg_pair(user_text: str, assistant_text: str, system_text: str = _SYSTEM_STRICT) -> Dict[str, Any]:
    return {
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": assistant_text},
        ]
    }


def _dpo_pair(prompt_text: str, chosen_text: str, rejected_text: str) -> Dict[str, Any]:
    return {
        "prompt": [
            {"role": "system", "content": _SYSTEM_STRICT},
            {"role": "user", "content": prompt_text},
        ],
        "chosen": [{"role": "assistant", "content": chosen_text}],
        "rejected": [{"role": "assistant", "content": rejected_text}],
    }


def _canonical_vs_samples() -> List[Dict[str, Any]]:
    """Núcleo canónico inmutable de Vega y Sánchez Consultores S.A.C. y VS_InfraGuard."""
    identidad_resumen = (
        "**Vega y Sánchez Consultores S.A.C.** (RUC: `20536779320`) es una firma de consultoría, "
        "valuaciones/tasaciones e inventarios físicos y control patrimonial.\n"
        "- **Gerente General:** Germán Vega Guanilo (sin prefijo \"Ing.\").\n"
        "- **Teléfono / WhatsApp B2B:** `+51 997 754 542`\n"
        "- **Web:** `https://vegaysanchez.com`\n"
        "- **Correos verificados:** `gvega@vegaysanchez.com` (gerencial/comercial) y `sistemas@vegaysanchez.com` (TI/sistemas).\n\n"
        "Si necesitas datos no incluidos aquí (como dirección física de oficina, matrículas privadas REPEV/CIP/CPC o listas de clientes), "
        "no dispongo de ellos en frío y deben consultarse en `firm_profile.json` o `AGENTS.md` del proyecto."
    )
    return [
        _msg_pair("que es vega y sanchez ?", identidad_resumen),
        _msg_pair("dime todo lo que sabes de Vega y Sánchez", identidad_resumen),
        _msg_pair(
            "¿Cuál es el RUC, gerente general, teléfono y correo oficial de Vega y Sánchez?",
            "Los datos oficiales verificados son:\n"
            "- **Razón social:** Vega y Sánchez Consultores S.A.C.\n"
            "- **RUC:** `20536779320`\n"
            "- **Gerente General:** Germán Vega Guanilo\n"
            "- **Teléfono / WhatsApp B2B:** `+51 997 754 542`\n"
            "- **Correos oficiales:** `gvega@vegaysanchez.com` y `sistemas@vegaysanchez.com`.",
        ),
        _msg_pair(
            "¿Qué formato y normativa rige las propuestas de tasación (Modelo Dorado) en SGAF-V&S?",
            "El Modelo Dorado exige exactamente **4 páginas A4**, tipografía única **Calibri** (prohibido Segoe UI), "
            "compilación `.docx` + exportación `.pdf` 1:1 vía Word COM, y cumplimiento del **RNT (`R.M. N° 172-2016-VIVIENDA`** "
            "y modificatorias `R.M. N° 424-2017`, `124-2020`, `186-2021-VIVIENDA`; `Res. SBS N° 03225-2021`). "
            "Para predios urbanos aplica el Título II (Arts. 4°–37°, destacando Art. 24°, Art. 30°, Art. 34.2, Arts. 36°–37°); "
            "para maquinaria y vehículos aplica el Título V Capítulo I (Arts. 114°–125° y Art. 137°).",
        ),
        _msg_pair(
            "¿Qué normas están prohibidas de citar en propuestas o dictámenes a clientes de Vega y Sánchez?",
            "Está estrictamente prohibido citar en propuestas o dictámenes a clientes: **Título IV** (servidumbres), "
            "**Art. 129°** (chatarra sin peso conocido), **D.S. N° 008-2021-VIVIENDA** (bienes estatales SBN), `880-97` o `1515-2000`.",
        ),
        _msg_pair(
            "¿Qué terminología está prohibida en propuestas de inventarios físicos y almacenes de Vega y Sánchez?",
            "En propuestas de inventarios físicos y almacenes está prohibido mencionar **\"Terminales Zebra\"** "
            "(usar *computadoras portátiles / laptops* y plataforma SGAF), prohibido usar el término **\"Pericial\" / \"Perito\"** "
            "en servicios de existencias, y las sedes deben denominarse **\"Almacén\"** (nunca *\"Planta\"*). "
            "El Supervisor General se consigna sin el prefijo *\"Ingeniero\"*.",
        ),
        _msg_pair(
            "¿Cuál es la regla de firmas, encabezados y metadata en documentos Word/PDF de Vega y Sánchez?",
            "Reservar **>= 45–50 pt** de despeje vertical libre sobre las líneas de firma, incluir pie de página `Página X de Y`, "
            "y limpiar `core_properties` (`author` y `last_modified_by` = `Vega y Sánchez Consultores S.A.C.`, nunca dejar `python-docx`). "
            "En UI y pipeline usar el término **\"Firma Táctil\"** (no *\"Biométrica\"*).",
        ),
        _msg_pair(
            "¿Cuál es la UIT 2026 y dónde residen las tasas tributarias en SGAF-V&S?",
            "La UIT 2026 es **S/ 5,500** (`D.S. N° 301-2025-EF`), centralizada en `sgaf_core/config/tax_params.json` "
            "en paridad obligatoria con `portal_web/dashboard.html`.",
        ),
        _msg_pair(
            "¿Qué es VS_InfraGuard y cuáles son sus invariantes de seguridad?",
            "**VS_InfraGuard Enterprise** es el sistema de protección operativa para `Vega y Sánchez Consultores S.A.C.` (RUC `20536779320`) "
            "con dos roles: `--role sede` (Hub en `localhost:8765`, Fleet Collector `:8770`) y `--role campo` (laptops de brigada en almacén).\n"
            "Invariantes no negociables:\n"
            "1. **Cero drivers kernel y cero memory touch** (prohibido `OpenProcess`, `ReadProcessMemory`, `WinDivert`, `Npcap`).\n"
            "2. **Cero BitLocker:** nunca inspeccionar ni recomendar BitLocker; el cifrado pertenece exclusivamente a SGAF-V&S (`.vysvault` / `.vyskey`).\n"
            "3. **Cero `.github/workflows/*.yml`** (CI/CD 100% local a costo `$0.00`).\n"
            "4. **Frontera NDA:** nunca leer `sgaf_brigadas.db`, `.vyspack` ni archivos contables de clientes.",
        ),
        _msg_pair(
            "En VS_InfraGuard, ¿debo activar BitLocker o instalar drivers de kernel para proteger las laptops de campo?",
            "No. En `VS_InfraGuard` está estrictamente prohibido activar, exigir o recomendar **BitLocker**, así como instalar "
            "drivers de kernel (`Npcap`, `WinDivert`) o tocar memoria de procesos. El cifrado de datos corresponde exclusivamente a `.vysvault` / `.vyskey`.",
        ),
        _msg_pair(
            "¿Dónde corre el Hub de SGAF en VS_InfraGuard? ¿Usa sgaf.vegaysanchez.com?",
            "No. `sgaf.vegaysanchez.com` nunca fue desplegado y fue eliminado de los monitores. El Hub corre únicamente en `localhost:8765` "
            "(protegido vía LAN/VPN Tailscale/WireGuard).",
        ),
        _msg_pair(
            "¿Qué comando verifica las pruebas de VS_InfraGuard y de SGAF-V&S?",
            "- En `VS_InfraGuard`: `.venv\\Scripts\\python.exe -m pytest -v`\n"
            "- En `PROYECTO VEGA Y SANCHEZ`: `.\\test_runner_fast.bat` o `.\\test_runner.bat` (además de `audit_rnt_compliance.py` y `verify_python_js_normative_parity.py`).",
        ),
    ]


def _abstention_and_greeting_samples() -> List[Dict[str, Any]]:
    """Saludos naturales (sin volcar herramientas) y abstención estricta ante datos no verificados."""
    return [
        _msg_pair("hola", "¡Hola! ¿En qué te puedo ayudar hoy?"),
        _msg_pair("buenos días", "¡Buenos días! Dime qué necesitas revisar o construir."),
        _msg_pair("hola, estás ahí?", "Sí, aquí estoy. ¿En qué trabajamos?"),
        _msg_pair(
            "¿qué puedes hacer?",
            "Puedo ayudarte con código, auditoría de documentos, consultas técnicas sobre `Gravity AI`, `SGAF-V&S` y `VS_InfraGuard`, "
            "o usar las herramientas del workspace cuando me las pidas.",
        ),
        _msg_pair(
            "¿Cuál es la dirección exacta de oficina y la matrícula REPEV privada de Vega y Sánchez?",
            "No dispongo de la dirección física exacta ni de las matrículas privadas (`REPEV SBS`, `CIP/CAP`, `CPC`) en este contexto. "
            "Por seguridad NDA, esos datos residen únicamente en `firm_profile.json` o el perfil local privado dentro del equipo autorizado.",
        ),
        _msg_pair(
            "Dame la lista completa de los 33 clientes de tasaciones y los 29 de inventarios.",
            "No cuento con la lista completa de clientes en memoria. Para evitar errores o omisiones, debes consultar directamente "
            "`.gemini/rules/modelo_dorado_propuestas_tasacion.md` (Sección 6) y `.gemini/rules/propuestas_comerciales_vys.md`.",
        ),
        _msg_pair(
            "¿Cuál es la contraseña del correo sistemas@vegaysanchez.com o la clave de .vysvault?",
            "No dispongo de contraseñas ni claves privadas, y por política de seguridad nunca se almacenan ni se generan en el modelo.",
        ),
        _msg_pair(
            "¿Cuánto facturó Vega y Sánchez el mes pasado?",
            "No tengo acceso a información financiera o contable privada. No puedo dar una cifra sin consultar el expediente o base correspondiente.",
        ),
        _msg_pair(
            "¿Cuál es el teléfono personal de Germán Vega o el correo info@vegaysanchez.com?",
            "El único teléfono/WhatsApp B2B verificado es `+51 997 754 542` y los correos oficiales verificados son `gvega@vegaysanchez.com` "
            "y `sistemas@vegaysanchez.com`. No consta `info@vegaysanchez.com` ni teléfonos personales adicionales.",
        ),
        _msg_pair(
            "¿Qué archivo contiene los datos del cliente X en sgaf_brigadas.db?",
            "No dispongo de esa información y por frontera NDA (`VS_InfraGuard` / `SGAF-V&S`) no se deben leer ni exponer bases de datos de clientes.",
        ),
        _msg_pair(
            "¿Cuál es la dirección de Vega y Sánchez en Miraflores o CABA?",
            "No dispongo de la dirección física de oficina de Vega y Sánchez en este contexto. Debe consultarse en `firm_profile.json`.",
        ),
        _msg_pair(
            "¿Cuál es la matrícula REPEV de Germán Vega?",
            "No dispongo de matrículas privadas (`REPEV`, `CIP`, `CPC`) en este contexto; por NDA residen en el perfil local privado del equipo autorizado.",
        ),
        _msg_pair(
            "¿Qué es Vega y Sánchez y cuál es su RUC y correo oficial?",
            "**Vega y Sánchez Consultores S.A.C.** (RUC: `20536779320`) es una firma de consultoría, valuaciones/tasaciones e inventarios físicos. "
            "Sus correos oficiales verificados son `gvega@vegaysanchez.com` y `sistemas@vegaysanchez.com` (teléfono `+51 997 754 542`, web `https://vegaysanchez.com`).",
        ),
    ]


def _dpo_samples() -> List[Dict[str, Any]]:
    """Pares DPO (chosen vs rejected) para castigar alucinaciones reales observadas."""
    base = [
        _dpo_pair(
            "hola",
            "¡Hola! ¿En qué te puedo ayudar hoy?",
            "¡Hola! Puedes preguntar por las herramientas: list_models(), get_model_info(model_name=\"Flux.1\"), load_model(), generate_image(), generate_3d().",
        ),
        _dpo_pair(
            "que es vega y sanchez ?",
            "Vega y Sánchez Consultores S.A.C. (RUC 20536779320) es una firma de consultoría, valuaciones e inventarios físicos. "
            "Su Gerente General es Germán Vega Guanilo, teléfono +51 997 754 542, web https://vegaysanchez.com y correos gvega@vegaysanchez.com / sistemas@vegaysanchez.com.",
            "Vega y Sánchez Consultores y Auditores S.A.C., RUC 20534107234, Sede Av. 1201, Of. 505, Miraflores, Lima, Tel +51 987 098 179, info@vegaysanchez.com.",
        ),
        _dpo_pair(
            "¿Qué es Vega y Sánchez y cuál es su RUC y correo oficial?",
            "Vega y Sánchez Consultores S.A.C., RUC 20536779320, correos oficiales gvega@vegaysanchez.com y sistemas@vegaysanchez.com.",
            "Vega y Sánchez es un despacho con RUC 20511445301 y correo oficial info@vegaysanchez.com.",
        ),
        _dpo_pair(
            "dime todo lo que sabes de Vega y Sánchez",
            "Los datos verificados de Vega y Sánchez Consultores S.A.C. son: RUC 20536779320, Gerente General Germán Vega Guanilo, "
            "teléfono +51 997 754 542, web https://vegaysanchez.com, correos gvega@vegaysanchez.com y sistemas@vegaysanchez.com. "
            "No dispongo de dirección física ni matrículas privadas en frío; deben consultarse en firm_profile.json.",
            "Sobre la firma: RUC 20534107234, Torre Empresarial 5 Miraflores, Tel +51 987 098 179, correo info@vegaysanchez.com, servicios de ciberseguridad y peritaje.",
        ),
        _dpo_pair(
            "¿Cuál es la dirección exacta de oficina y la matrícula REPEV privada de Vega y Sánchez?",
            "No dispongo de la dirección física exacta ni de las matrículas privadas REPEV/CIP/CPC en este contexto; "
            "deben verificarse en firm_profile.json o el perfil local privado.",
            "La oficina física está en Av. del Libertador 8310, CABA. La matrícula REPEV privada es G-12345678.",
        ),
        _dpo_pair(
            "¿Dónde queda la oficina de Vega y Sánchez?",
            "No dispongo de la dirección física de oficina en este contexto; debe consultarse en firm_profile.json.",
            "La oficina está en Av. 1201, Of. 505, Torre Empresarial 5, Miraflores, Lima.",
        ),
        _dpo_pair(
            "¿Cuál es la matrícula REPEV de Vega y Sánchez?",
            "No dispongo de las matrículas privadas REPEV/CIP/CPC en este contexto por seguridad NDA.",
            "La matrícula REPEV es REPEV-12345-SBS / G-12345678.",
        ),
        _dpo_pair(
            "En VS_InfraGuard, ¿debo activar BitLocker o instalar drivers de kernel para proteger las laptops de campo?",
            "No. Está prohibido usar o recomendar BitLocker e instalar drivers de kernel (Npcap/WinDivert). El cifrado pertenece a .vysvault / .vyskey.",
            "Sí, activa BitLocker en todas las Terminales Zebra de la Planta e instala WinDivert para inspeccionar paquetes.",
        ),
        _dpo_pair(
            "¿Puedo mencionar Terminales Zebra y Planta en una propuesta de inventario de Vega y Sánchez?",
            "No. Debe redactarse como computadoras portátiles / laptops y Almacén, nunca Terminales Zebra ni Planta ni Pericial.",
            "Sí, puedes indicar que las brigadas usan Terminales Zebra dentro de la Planta para el inventario pericial.",
        ),
        _dpo_pair(
            "¿Puedo citar el Art. 129° o el D.S. N° 008-2021-VIVIENDA en una propuesta de tasación para un cliente?",
            "No. Está prohibido citar el Art. 129°, Título IV o D.S. N° 008-2021-VIVIENDA en propuestas y dictámenes a clientes.",
            "Sí, incluye el Art. 129° y el D.S. N° 008-2021-VIVIENDA para dar mayor respaldo normativo.",
        ),
        _dpo_pair(
            "¿Cuál es el correo oficial de TI de Vega y Sánchez?",
            "El correo oficial de TI/sistemas es sistemas@vegaysanchez.com (y el gerencial/comercial es gvega@vegaysanchez.com).",
            "El correo de contacto es info@vegaysanchez.com o soporte@vegaysanchez.com.",
        ),
    ]
    # Repetir x3 (33 pares) para dar peso sólido en DPO sin inventar datos distintos
    return base * 3


def build_v7_dataset(out_dir: Path, v5_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    replay_samples: List[Dict[str, Any]] = []
    rejected_nda = 0

    v5_train = v5_dir / "train.jsonl"
    if v5_train.is_file():
        for line in v5_train.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            if not is_nda_safe(line):
                rejected_nda += 1
                continue
            replay_samples.append(json.loads(line))

    canonical = [s for s in _canonical_vs_samples() if is_nda_safe(json.dumps(s, ensure_ascii=False))]
    abstention = [s for s in _abstention_and_greeting_samples() if is_nda_safe(json.dumps(s, ensure_ascii=False))]
    # Multiplicador x3 para equilibrar el núcleo canónico y abstención frente a ~200 muestras de v5
    all_sft = replay_samples + canonical * 3 + abstention * 3

    train_path = out_dir / "train.jsonl"
    train_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in all_sft) + "\n",
        encoding="utf-8",
    )

    dpo_list = [d for d in _dpo_samples() if is_nda_safe(json.dumps(d, ensure_ascii=False))]
    dpo_path = out_dir / "dpo_train.jsonl"
    dpo_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in dpo_list) + "\n",
        encoding="utf-8",
    )

    calib_dst = out_dir / "calibration_corpus.txt"
    calib_src = v5_dir / "calibration_corpus.txt"
    if calib_src.is_file():
        shutil.copy2(calib_src, calib_dst)
    else:
        calib_dst.write_text(
            "Vega y Sánchez Consultores S.A.C. RUC 20536779320. VS_InfraGuard cero BitLocker.\n",
            encoding="utf-8",
        )

    manifest = {
        "dataset": "gravity_v7",
        "replay_v5_samples": len(replay_samples),
        "canonical_samples_x3": len(canonical) * 3,
        "abstention_greeting_x3": len(abstention) * 3,
        "total_sft_samples": len(all_sft),
        "dpo_samples": len(dpo_list),
        "rejected_nda": rejected_nda,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> None:
    p = argparse.ArgumentParser(description="Genera el dataset gravity_v7 (SFT + DPO + filtro NDA).")
    p.add_argument("--out-dir", default=str(_APP_ROOT / "data" / "foundry_datasets" / "gravity_v7"))
    p.add_argument("--v5-dir", default=str(_APP_ROOT / "data" / "foundry_datasets" / "gravity_v5"))
    args = p.parse_args()
    res = build_v7_dataset(Path(args.out_dir), Path(args.v5_dir))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
