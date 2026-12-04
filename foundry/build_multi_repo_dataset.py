"""Gravity Model Foundry — Balanced Multi-Repo & Field-Ops Dataset Builder (v4).
Balances tool-calling across all IDE/Auditor tools and deepens field-operation coverage
for PROYECTO VEGA Y SANCHEZ alongside VS_InfraGuard, PROYECTO RED, and Sovereign-Guard.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import workspace_manager  # noqa: E402
from kernel.model_foundry import _curated_seed_examples, export_training_bundle, sanitize_text  # noqa: E402
from kernel.tools_ide import IDE_TOOL_SCHEMAS  # noqa: E402

TARGET_REPOS: List[Tuple[str, Path]] = [
    ("PROYECTO VEGA Y SANCHEZ", Path(r"F:\PROYECTO VEGA Y SANCHEZ")),
    ("VS_InfraGuard", Path(r"F:\VS_InfraGuard")),
    ("PROYECTO RED", Path(r"F:\PROYECTO RED")),
    ("Sovereign-Guard", Path(r"F:\Sovereign-Guard")),
]

SKIP_DIRS = frozenset({
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache",
    "dist", "build", "target", "bin", "data", "Entregables_Para_Envio",
    "Archivos para prueba", "Firma_Digital_Rodrigo_Vega", "Instaladores_Y_Accesos",
    "release-assets", "legacy", "ort-wasm", "store_assets",
})

TOOLS = [
    t for t in IDE_TOOL_SCHEMAS
    if t["function"]["name"] in {"list_dir", "read_file", "search_code", "edit_file", "write_file", "run_terminal"}
]

SYS_DIRECT = (
    "Eres Gravity AI, ingeniero y auditor técnico local-first. "
    "Responde de forma directa, exacta y concisa en español técnico sin texto innecesario."
)


def _split_markdown_sections(text: str) -> List[Tuple[str, str]]:
    sections: List[Tuple[str, str]] = []
    cur_title = ""
    cur_lines: List[str] = []
    for line in text.splitlines():
        m = re.match(r"^#{1,3}\s+(.+?)\s*$", line)
        if m:
            if cur_title and cur_lines:
                body = "\n".join(cur_lines).strip()
                if len(body) >= 90:
                    sections.append((cur_title, body))
            cur_title = m.group(1).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_title and cur_lines:
        body = "\n".join(cur_lines).strip()
        if len(body) >= 90:
            sections.append((cur_title, body))
    return sections


def _ast_summary(py_path: Path, rel_path: str) -> str:
    try:
        src = py_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
    except Exception:
        return ""
    lines = src.splitlines()
    out: List[str] = [f"Archivo `{rel_path}` ({len(lines)} líneas)."]
    doc = (ast.get_docstring(tree) or "").strip()
    if doc:
        out.append(f"Propósito: {doc.splitlines()[0][:180]}")
    classes: List[str] = []
    funcs: List[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                m.name for m in node.body
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("__")
            ]
            classes.append(f"`{node.name}` (métodos: {', '.join(methods[:8]) or 'sin métodos públicos'})")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            funcs.append(f"`{node.name}()`")
    if classes:
        out.append("Clases principales: " + "; ".join(classes[:6]) + ".")
    if funcs:
        out.append("Funciones públicas: " + ", ".join(funcs[:12]) + ".")
    if not classes and not funcs:
        return ""
    return sanitize_text("\n".join(out))


def _tc_sample(user_prompt: str, tool_name: str, args: Dict[str, Any], idx: int) -> Dict[str, Any]:
    return {
        "messages": [
            {"role": "system", "content": "Usa la herramienta exacta del esquema JSON."},
            {"role": "user", "content": user_prompt},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": f"call_v4_{idx}",
                    "type": "function",
                    "function": {"name": tool_name, "arguments": json.dumps(args, ensure_ascii=False)},
                }],
            },
        ],
        "tools": TOOLS,
    }


def _balanced_tool_examples() -> List[Dict[str, Any]]:
    cases = [
        # edit_file (explicitly diverse targets & files — direct replacement when exact strings given)
        ("Reemplaza port=8000 por port=7860 en bridge_server.py", "edit_file", {"path": "bridge_server.py", "target": "port=8000", "replacement": "port=7860"}),
        ("Edita bridge_server.py cambiando port=8000 por port=7860", "edit_file", {"path": "bridge_server.py", "target": "port=8000", "replacement": "port=7860"}),
        ("Cambia DEBUG = True por DEBUG = False en sgaf_core/settings.py", "edit_file", {"path": "sgaf_core/settings.py", "target": "DEBUG = True", "replacement": "DEBUG = False"}),
        ("Actualiza timeout=10 a timeout=30 en config.py", "edit_file", {"path": "config.py", "target": "timeout=10", "replacement": "timeout=30"}),
        ("Reemplaza 'Planta' por 'Almacén' en todas las ocurrencias de propuesta.md", "edit_file", {"path": "propuesta.md", "target": "Planta", "replacement": "Almacén", "replace_all": True}),
        ("Cambia HOST = '0.0.0.0' por HOST = '127.0.0.1' en server/app.py", "edit_file", {"path": "server/app.py", "target": "HOST = '0.0.0.0'", "replacement": "HOST = '127.0.0.1'"}),
        ("Modifica max_steps=8 por max_steps=12 en kernel/agent.py", "edit_file", {"path": "kernel/agent.py", "target": "max_steps=8", "replacement": "max_steps=12"}),
        ("Sustituye 'Terminales Zebra' por 'computadoras portátiles' en informe.md", "edit_file", {"path": "informe.md", "target": "Terminales Zebra", "replacement": "computadoras portátiles"}),
        # run_terminal (pytest, field scripts, git, batch runners)
        ("Ejecuta pytest -q en el workspace", "run_terminal", {"command": "pytest -q"}),
        ("Corre las pruebas rápidas de SGAF en PROYECTO VEGA Y SANCHEZ", "run_terminal", {"command": ".\\test_runner_fast.bat", "timeout": 120}),
        ("Ejecuta python -B tools/audit_rnt_compliance.py", "run_terminal", {"command": "python -B tools/audit_rnt_compliance.py"}),
        ("Corre python -B tools/verify_python_js_normative_parity.py en terminal", "run_terminal", {"command": "python -B tools/verify_python_js_normative_parity.py"}),
        ("Ejecuta .\\.venv\\Scripts\\pytest.exe -v tests/test_doc_auditor.py", "run_terminal", {"command": ".\\.venv\\Scripts\\pytest.exe -v tests/test_doc_auditor.py"}),
        ("Ejecuta python generar_propuesta_tasacion.py en el directorio actual", "run_terminal", {"command": "python generar_propuesta_tasacion.py", "timeout": 90}),
        # write_file
        ("Crea el archivo notas_campo.txt con el texto 'Brigada lista'", "write_file", {"path": "notas_campo.txt", "content": "Brigada lista\n"}),
        ("Escribe un archivo config_local.json con {\"modo\":\"campo\"}", "write_file", {"path": "config_local.json", "content": "{\"modo\": \"campo\"}\n"}),
        ("Genera checklist.md con '- Verificar A4' en la raíz", "write_file", {"path": "checklist.md", "content": "- Verificar A4\n"}),
        # read_file
        ("Lee líneas 1 a 80 de kernel/agent.py", "read_file", {"path": "kernel/agent.py", "start_line": 1, "end_line": 80}),
        ("Lee las líneas 1 a 100 de docs/GUIA_OPERATIVA_CAMPO_PASO_A_PASO.md", "read_file", {"path": "docs/GUIA_OPERATIVA_CAMPO_PASO_A_PASO.md", "start_line": 1, "end_line": 100}),
        ("Muestra el contenido de AGENTS.md líneas 1 a 76", "read_file", {"path": "AGENTS.md", "start_line": 1, "end_line": 76}),
        # search_code
        ("Busca donde se define resolve_safe en el workspace", "search_code", {"query": "resolve_safe"}),
        ("Busca get_firm_profile dentro de sgaf_core", "search_code", {"query": "get_firm_profile", "subpath": "sgaf_core"}),
        ("Encuentra dónde se configura el firewall en sovereign_guard", "search_code", {"query": "firewall", "subpath": "sovereign_guard"}),
        # list_dir
        ("Lista los archivos dentro de kernel", "list_dir", {"path": "kernel"}),
        ("Lista el contenido del directorio vs_infraguard", "list_dir", {"path": "vs_infraguard"}),
        ("Lista los archivos en docs", "list_dir", {"path": "docs"}),
    ]
    out: List[Dict[str, Any]] = []
    # Repeat balanced set twice so tool-calling gradient is strong and unbiased
    idx = 1
    for _ in range(2):
        for prompt, tool, args in cases:
            out.append(_tc_sample(prompt, tool, args, idx))
            idx += 1
    return out


def _strict_rules_and_field_examples() -> List[Dict[str, Any]]:
    pairs = [
        ("Sigue las restricciones literalmente sin agregar texto extra.", "Responde SOLO con el código exacto de resolución ministerial citado aquí: 'Conforme a R.M. N° 172-2016-VIVIENDA vigente'.", "R.M. N° 172-2016-VIVIENDA"),
        ("Sigue las restricciones literalmente sin agregar texto extra.", "Enumera exactamente estos 3 formatos permitidos separados por coma y nada más: A4, Letter, Legal.", "A4, Letter, Legal"),
        ("Sigue las restricciones literalmente sin agregar texto extra.", "Devuelve únicamente JSON válido: {\"ok\": true, \"pages\": 4}.", "{\"ok\": true, \"pages\": 4}"),
        ("Sigue las restricciones literalmente sin agregar texto extra.", "Responde SOLO con el RUC citado aquí: 'Vega y Sánchez Consultores S.A.C. (RUC 20536779320)'.", "20536779320"),
        (SYS_DIRECT, "¿Cuántas páginas exactas, márgenes y tipografía exige el Modelo Dorado de propuestas de tasación V&S?", "Exactamente 4 páginas A4 (21.00 × 29.70 cm), márgenes Superior 1.50 cm, Inferior 1.40 cm, Izquierdo 1.20 cm, Derecho 1.20 cm, y tipografía única Calibri (cero Segoe UI)."),
        (SYS_DIRECT, "¿Qué términos están prohibidos en propuestas de inventarios físicos y almacenes según AGENTS.md de V&S?", "Están prohibidos: 'Terminales Zebra' (usar computadoras portátiles/laptops y plataforma SGAF), 'Pericial'/'Perito' en servicios de existencias, 'Planta' (usar 'Almacén') y 'Ingeniero' junto a Supervisor General."),
        (SYS_DIRECT, "¿Cuál es la norma matriz del RNT y sus capítulos para predios urbanos vs maquinaria/vehículos?", "Norma matriz: R.M. N° 172-2016-VIVIENDA (modificatorias R.M. N° 424-2017, 124-2020 y 186-2021-VIVIENDA). Predios urbanos: Título II (Caps. I–V, Arts. 4°–37°). Maquinaria, vehículos y equipos: Título V — Capítulo I (Arts. 114°–125° y Art. 137°). Prohibido citar Título IV, Art. 129° o D.S. N° 008-2021-VIVIENDA en propuestas a clientes."),
        (SYS_DIRECT, "¿Cuántos clientes tiene la cartera cerrada de tasaciones vs inventarios en V&S?", "33 clientes exclusivos en propuestas de tasaciones y 29 clientes corporativos completos en inventarios/almacenes; nunca deben mezclarse."),
        (SYS_DIRECT, "En la interfaz y pipeline de SGAF V&S, ¿cómo debe denominarse la firma del cliente/supervisor y dónde van los archivos internos?", "Debe denominarse 'Firma Táctil' (nunca 'Biométrica'). Los archivos internos (Checklist_Revision_Interna_*, Contexto_Editable_*, 0_Presentacion_Ejecutiva_Socios_VS.html) deben mantenerse aislados dentro de Uso_Interno_VS/ y excluidos del ZIP de entrega."),
        (SYS_DIRECT, "¿Qué prefijo está prohibido anteponer al nombre del Gerente General de V&S y cuáles son sus canales verificados?", "El nombre es Germán Vega Guanilo sin prefijo 'Ing.'. Canales verificados: +51 997 754 542, https://vegaysanchez.com, gvega@vegaysanchez.com y sistemas@vegaysanchez.com."),
        # Grounded context -> exact extraction + anti-hallucination examples
        (
            "Responde SOLO usando el contexto dado. Si un dato no figura en el contexto, indícalo sin inventar.\n\nContexto:\n- Propuestas de Tasación: 4 páginas A4 (1.5 / 1.4 / 1.2 / 1.2 cm), tipografía única Calibri, cartera exclusiva de 33 clientes.\n- Propuestas de Inventarios: 29 clientes corporativos, prohibido 'Terminales Zebra', 'Pericial' y 'Planta' (usar 'Almacén').",
            "¿Cuántas páginas, tipografía y clientes aplican a Tasación vs Inventarios?",
            "Tasación: 4 páginas A4, tipografía Calibri y cartera exclusiva de 33 clientes. Inventarios: 29 clientes corporativos, prohibiendo 'Terminales Zebra', 'Pericial' y 'Planta' (usar 'Almacén').",
        ),
        (
            "Responde SOLO usando el contexto dado. Si un dato no figura en el contexto, indícalo sin inventar.\n\nContexto:\nNorma matriz RNT: R.M. N° 172-2016-VIVIENDA. Predios urbanos: Título II (Arts. 4°–37°). Maquinaria y vehículos: Título V — Capítulo I (Arts. 114°–125°). Prohibido citar Título IV o Art. 129°.",
            "¿Qué norma matriz y qué capítulo aplican a maquinaria y vehículos?",
            "Aplica la norma matriz R.M. N° 172-2016-VIVIENDA, Título V — Capítulo I (Arts. 114°–125°). Está prohibido citar el Título IV o el Art. 129°.",
        ),
        (
            "Responde SOLO usando el contexto dado. Si un dato no figura en el contexto, indícalo sin inventar.\n\nContexto:\nEn UI y sgaf_core/pipeline/ usar 'Firma Táctil' (no 'Biométrica'). Mantener archivos internos dentro de Uso_Interno_VS/ excluidos del ZIP de entrega.",
            "¿Cuál es el nombre oficial de la firma y qué clave Wi-Fi usa el servidor?",
            "El nombre oficial es 'Firma Táctil' (nunca 'Biométrica') y los archivos internos van en Uso_Interno_VS/. La clave Wi-Fi no figura en el contexto proporcionado.",
        ),
    ]
    out: List[Dict[str, Any]] = []
    for _ in range(2):
        for sys_p, usr_p, ans in pairs:
            out.append({
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": usr_p},
                    {"role": "assistant", "content": ans},
                ]
            })
    return out


def _collect_repo_samples(repo_name: str, repo_root: Path, max_md_sections: int, max_py_files: int) -> Tuple[List[Dict[str, Any]], List[str]]:
    samples: List[Dict[str, Any]] = []
    calib: List[str] = []
    if not repo_root.is_dir():
        return samples, calib

    md_files: List[Path] = []
    priority_files = [
        "AGENTS.md",
        "docs/GUIA_OPERATIVA_CAMPO_PASO_A_PASO.md",
        "docs/SOP_SUPERVISOR_CAMPO_1PAG.md",
        "docs/RUNBOOK_OPERACION_Y_RECUPERACION.md",
        "docs/MANUAL_OPERATIVO.md",
        "docs/SEGURIDAD_Y_DESPLIEGUE_CAMPO.md",
        "docs/GOBERNANZA_Y_ESTANDAR_PROPUESTAS_VYS.md",
        "docs/REGLA_NORMATIVA_RNT_PERU.md",
        "GEMINI.md",
        "ARCHITECTURE.md",
        "ADMIN_MANUAL.md",
        "README.md",
        "SECURITY.md",
    ]
    for rel_p in priority_files:
        p = repo_root / rel_p
        if p.is_file() and p not in md_files:
            md_files.append(p)
    for sub in (".gemini/rules", "docs", ".agents/skills", "specs"):
        sp = repo_root / sub
        if sp.is_dir():
            for mf in sorted(sp.rglob("*.md")):
                if not any(part in SKIP_DIRS for part in mf.parts) and mf not in md_files:
                    md_files.append(mf)

    md_added = 0
    for mf in md_files:
        if md_added >= max_md_sections:
            break
        try:
            raw = sanitize_text(mf.read_text(encoding="utf-8", errors="replace")).strip()
        except Exception:
            continue
        if not raw:
            continue
        rel = str(mf.relative_to(repo_root)).replace("\\", "/")
        calib.append(f"# [{repo_name}] {rel}\n{raw[:1600]}")
        for heading, body in _split_markdown_sections(raw):
            if md_added >= max_md_sections:
                break
            clean_body = body[:1000].strip()
            samples.append({
                "messages": [
                    {"role": "system", "content": SYS_DIRECT},
                    {"role": "user", "content": f"En el proyecto {repo_name} ({rel}), explica de forma precisa la sección '{heading}'."},
                    {"role": "assistant", "content": clean_body},
                ]
            })
            md_added += 1

    py_files: List[Path] = []
    for pf in sorted(repo_root.rglob("*.py")):
        if any(part in SKIP_DIRS for part in pf.parts):
            continue
        if pf.name.startswith("test_") or pf.name == "__init__.py":
            continue
        py_files.append(pf)

    py_added = 0
    for pf in py_files:
        if py_added >= max_py_files:
            break
        rel = str(pf.relative_to(repo_root)).replace("\\", "/")
        summary = _ast_summary(pf, rel)
        if not summary:
            continue
        calib.append(f"# [{repo_name}] AST {rel}\n{summary}")
        samples.append({
            "messages": [
                {"role": "system", "content": SYS_DIRECT},
                {"role": "user", "content": f"¿Qué clases y funciones principales define `{rel}` en `{repo_name}`?"},
                {"role": "assistant", "content": summary},
            ]
        })
        py_added += 1

    return samples, calib


def _vs_corporate_and_domain_examples() -> List[Dict[str, Any]]:
    """Conocimiento corporativo profundo y dominio técnico de Vega & Sánchez Consultores S.A.C."""
    sys_vs = (
        "Eres el asistente experto de Vega y Sánchez Consultores S.A.C. "
        "Responde en español técnico con precisión normativa (RNT R.M. N° 172-2016-VIVIENDA, "
        "NIIF NIC 16/NIC 2/NIC 12, SUNAT PLE, REPEV SBS) y operativa (SGAF v5.5.0). "
        "Si un dato no te consta, indícalo sin inventar cifras ni normas."
    )
    qa_pairs = [
        # Identidad corporativa (múltiples variaciones naturales + anti-alucinación)
        (
            "que es vega y sanchez ?",
            "Vega y Sánchez Consultores S.A.C. (RUC 20536779320) es una firma peruana de consultoría en ingeniería patrimonial con más de 16 años de trayectoria continua (2010–2026) y más de 50 empresas clientes en minería, energía, industria, banca y agroexportación. Se especializa en: (1) Inventario físico y conciliación contable del activo fijo (NIC 16 / SBN / PLE 070100), (2) Inventario físico y conciliación de existencias (NIC 2 / PLE 120100), (3) Tasación de activos fijos y existencias bajo RNT (R.M. N° 172-2016-VIVIENDA) y SBS REPEV, y (4) Digitación y escaneo documental para fehaciencia tributaria SUNAT, operados mediante su plataforma propia SGAF v5.5.0. No es un dúo musical ni un modelo de IA.",
        ),
        (
            "vega y sanchez consultores ?",
            "Vega y Sánchez Consultores S.A.C. (RUC 20536779320) es la firma peruana líder en ingeniería patrimonial, inventarios físicos, conciliación contable ERP, tasaciones reglamentarias (R.M. N° 172-2016-VIVIENDA / REPEV SBS N° 03225-2021) y saneamiento documental SUNAT. Su sede está en Calle Central Mz. B Lt. 17 Of. 301, Urb. Los Girasoles, La Molina, Lima, Perú (web: https://www.vegaysanchez.com y https://vegaysanchez.github.io/, correo: gvega@vegaysanchez.com, tel: +51 997 754 542).",
        ),
        (
            "¿Qué servicios oficiales ofrece Vega y Sánchez Consultores S.A.C.?",
            "Ofrece 4 soluciones integradas de control patrimonial: 1) Inventario físico y conciliación del activo fijo (NIC 16, SBN, PLE 070100/070400); 2) Inventario físico y conciliación de existencias (NIC 2, PLE 120100, control FEFO y mermas); 3) Tasación de activos fijos y existencias (predios urbanos Título II y maquinaria/equipos/flotas Título V Cap. I RNT, Ross-Heidecke, REPEV SBS); 4) Digitación y escaneo de documentos del activo fijo (facturas, DUAs, leasing, reconstrucción PLE 7.1 y expedientes Art. 43° LIR para fehaciencia SUNAT).",
        ),
        (
            "¿Cuál es el RUC, dirección, teléfono, correo y web oficial de Vega y Sánchez?",
            "RUC: 20536779320. Razón social: Vega y Sánchez Consultores S.A.C. Dirección: Calle Central Mz. B Lt. 17 Of. 301, Urb. Los Girasoles, La Molina, Lima, Perú. Teléfono/WhatsApp: +51 997 754 542. Correo gerencial: gvega@vegaysanchez.com. Web oficial: https://www.vegaysanchez.com y portal técnico https://vegaysanchez.github.io/.",
        ),
        (
            "¿Cuántos clientes institucionales y corporativos atiende Vega y Sánchez?",
            "Cuenta con más de 50 organizaciones atendidas (2010–2026): exactamente 33 clientes institucionales en tasaciones (lista exclusiva en `.gemini/rules/modelo_dorado_propuestas_tasacion.md`) y 29 clientes corporativos en inventarios (`.gemini/rules/propuestas_comerciales_vys.md`).",
        ),
        # Tasaciones RNT y Ross-Heidecke
        (
            "¿Qué norma rige las tasaciones en el Perú y qué Títulos usa Vega y Sánchez?",
            "Rige el Reglamento Nacional de Tasaciones (RNT), aprobado por R.M. N° 172-2016-VIVIENDA y sus modificatorias (R.M. N° 424-2017, 124-2020 y 186-2021-VIVIENDA). Vega y Sánchez aplica el Título II (Capítulos I al V, Arts. 4° al 37°) para predios urbanos/inmuebles (incluyendo Art. 24° estudio de comparables y Art. 34.2 obras en proceso) y el Título V — Capítulo I (Arts. 114° al 125°) para bienes muebles, maquinaria, equipos y flotas vehiculares. Están prohibidos el Título IV, Art. 129° y normas derogadas como D.S. 008-2021-VIVIENDA, 880-97 o 1515-2000.",
        ),
        (
            "¿Cómo se calcula la tasación de maquinaria y equipos según el Título V Capítulo I del RNT?",
            "El flujo oficial de valuación reglamentaria (Arts. 114°–125° RNT) sigue 5 pasos: 1) VSN (Valor Similar Nuevo): cotización vigente incluyendo flete, seguro e internamiento; 2) Ot / RES: factor de obsolescencia tecnológica y valor residual; 3) D(E/T): depreciación según edad cronológica E sobre vida útil total T aplicando el método Ross-Heidecke; 4) Go: grado de operatividad tras inspección ocular según Tabla N° 14 del RNT; 5) VC: Valor Comercial final homologado con comparables de mercado.",
        ),
        (
            "¿Para qué sirven las tasaciones TREC y qué registro tiene la firma ante la SBS?",
            "Las tasaciones para pólizas TREC (Todo Riesgo Equipo Contratista) y seguros determinan la suma asegurable a Valor de Reposición a Nuevo (VRN) para evitar infraseguro. Vega y Sánchez cuenta con respaldo REPEV SBS N° 03225-2021 para valuaciones con validez ante bancos, aseguradoras, NIIF y SUNAT.",
        ),
        # Inventarios NIC 16 / NIC 2 y Conciliación
        (
            "¿Cómo ejecuta Vega y Sánchez un inventario físico y conciliación de activos fijos (NIC 16)?",
            "1) Levantamiento al 100% en planta con brigadas y app SGAF; 2) Etiquetado industrial duradero (poliéster plata 3M Code 128B/QR o placas metálicas remachadas) capturando marca, modelo, serie fabril, ubicación, centro de costo y jerarquía Padre-Hijo (NIC 16); 3) Foto dual forense y Firma Táctil en Pantalla; 4) Conciliación algorítmica en SGAF Studio Desktop (algoritmo húngaro/scipy) contra libros ERP (SAP, Oracle, Concar, Spring), identificando conciliados, sobrantes, faltantes y bienes para baja SBN/RAEE, con salida PLE 070100 y 070400.",
        ),
        (
            "¿Cómo se realiza el inventario físico de existencias bajo NIC 2?",
            "En almacenes y centros de distribución se ejecuta mediante doble conteo ciego, corte documentario estricto de guías/ingresos/salidas, control de lotes y vencimientos (FEFO), conciliación contra kárdex ERP, sustento técnico de mermas y desmedros, y generación del registro electrónico SUNAT PLE 120100.",
        ),
        # Saneamiento SUNAT y Fehaciencia
        (
            "¿En qué consiste el servicio de digitación, escaneo y saneamiento tributario SUNAT?",
            "Consiste en digitalizar en alta resolución facturas históricas, DUAs de importación, guías de remisión y contratos de leasing, extraer metadatos (RUC, serie, correlativo, fecha, moneda, monto) y enlazarlos 1:1 al código de plaqueta del activo. Además incluye reconstrucción del Registro de Activos Fijos PLE 7.1 (36 campos), depuración de Obras en Curso (Cuenta 339), cédula NIC 12 por revaluación voluntaria y armado de expedientes de baja por obsolescencia o desuso según Art. 43° de la Ley del Impuesto a la Renta (IR 29.5%) cumpliendo criterios de fehaciencia del Tribunal Fiscal (RTF).",
        ),
        # Tecnología SGAF v5.5.0 y Operaciones en Campo
        (
            "¿Qué es SGAF v5.5.0 y cómo opera en campo?",
            "SGAF v5.5.0 es la plataforma tecnológica propia de Vega y Sánchez (0 costo en licencias externas, 316 pruebas unitarias certificadas y cifrado AES-256 + RSA 2048-bit). Opera en dos modos: 1) SGAF Studio Desktop x64 en laptops Windows (`sgaf_desktop/main.py` y `sgaf_hub/server.py` en puerto 8765), capaz de conciliar 15,000 bienes en ~2.2 s y 50,000+ registros en ~8 s usando cruce húngaro (`scipy`), con Firma Táctil en Pantalla (`sgaf_desktop.py:1033-1041`); 2) Terminal PWA Brigada de Campo offline-first en Android/iOS (`portal_web/index.html`) con lector láser HID o cámara, geocerca GPS, foto dual forense y deltas QR HMAC-SHA256. El SGAF-V&S nunca usa ni menciona terminales Zebra.",
        ),
        (
            "¿Qué reglas exige el Modelo Dorado de propuestas y qué está prohibido entregar al cliente?",
            "El Modelo Dorado exige exactamente 4 páginas A4 (márgenes 1.5 / 1.4 / 1.2 / 1.2 cm) y tipografía única `Calibri` (cero `Segoe UI`). Está estrictamente prohibido incluir archivos de `Uso_Interno_VS/` (`Checklist_Revision_Interna_*`, `Contexto_Editable_*.yaml`, `0_Presentacion_Ejecutiva_Socios_VS.html`, `SGAF_Host_Vega_y_Sanchez.html`) dentro de `EXPEDIENTE_COMPLETO_VEGA_Y_SANCHEZ.zip` o `Entregables_Para_Envio/`, así como mencionar terminales Zebra.",
        ),
        (
            "¿Cómo diagnostico un fallo de sincronización en campo entre la PWA móvil y SGAF Hub?",
            "Verifica en orden: 1) Que `sgaf_hub/server.py` esté activo en el puerto 8765 en la laptop/servidor local (`uvicorn sgaf_hub.server:app --host 0.0.0.0 --port 8765`); 2) Que la tablet/móvil Android esté en la misma red LAN/hotspot y enrolada con token QR HMAC-SHA256 vigente; 3) Si no hay red, la Terminal PWA guarda los registros offline-first en local para exportar deltas multiparte cifrados apenas recupere conectividad sin perder fotos forenses ni conteos.",
        ),
    ]
    out: List[Dict[str, Any]] = []
    for q, a in qa_pairs:
        out.append({
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]
        })
    # Refuerzo adicional de identidad directa sin system prompt largo (para chat directo / frío)
    cold_qa = [
        (
            "que es vega y sanchez ?",
            "Vega y Sánchez Consultores S.A.C. (RUC 20536779320) es una firma peruana de ingeniería patrimonial con más de 16 años de experiencia (2010–2026), especializada en inventarios físicos y conciliación contable (NIC 16 / NIC 2), tasaciones bajo RNT (R.M. N° 172-2016-VIVIENDA) y REPEV SBS, y saneamiento documental SUNAT (PLE 070100), operada con su plataforma SGAF v5.5.0. Web: https://www.vegaysanchez.com.",
        ),
        (
            "¿A qué se dedica Vega y Sánchez Consultores S.A.C.?",
            "Se dedica al control físico, contable y tributario del patrimonio empresarial en el Perú: inventarios de activos fijos (NIC 16) y existencias (NIC 2), tasaciones comerciales y reglamentarias (RNT / SBS REPEV N° 03225-2021) y digitalización/saneamiento documental ante SUNAT con su software propio SGAF v5.5.0.",
        ),
        (
            "¿En qué áreas me puedes asistir como ingeniero o consultor de Vega y Sánchez?",
            "Puedo asistirte con precisión técnica en: 1) Tasaciones reglamentarias RNT (Título II predios urbanos y Título V Cap. I maquinaria/equipos con Ross-Heidecke y Tabla N° 14); 2) Inventarios físicos NIC 16 / NIC 2 y conciliación ERP (SAP, Oracle, Concar, Spring); 3) Saneamiento tributario SUNAT (PLE 070100/070400/120100, Art. 43° LIR, Cuenta 339, NIC 12); 4) Operación y soporte en campo de SGAF v5.5.0 (`sgaf_desktop`, `sgaf_hub`, PWA Android); y 5) Redacción de propuestas bajo el Modelo Dorado (4 páginas A4, Calibri).",
        ),
    ]
    for q, a in cold_qa:
        out.append({
            "messages": [
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]
        })
    return out


def build_v6_dataset() -> Dict[str, Any]:
    ws = workspace_manager.get()
    base = export_training_bundle(ws, version="v6", max_sessions=60)
    out_dir = Path(base["output_dir"])
    train_path = out_dir / "train.jsonl"
    calib_path = out_dir / "calibration_corpus.txt"

    samples: List[Dict[str, Any]] = [
        json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    samples.extend(_curated_seed_examples())
    samples.extend(_balanced_tool_examples())
    samples.extend(_strict_rules_and_field_examples())
    samples.extend(_vs_corporate_and_domain_examples())

    calib_parts: List[str] = [calib_path.read_text(encoding="utf-8")]
    repo_stats: Dict[str, int] = {}

    quotas = {
        "PROYECTO VEGA Y SANCHEZ": (36, 16),
        "VS_InfraGuard": (14, 10),
        "PROYECTO RED": (14, 6),
        "Sovereign-Guard": (14, 10),
    }
    for rname, rpath in TARGET_REPOS:
        md_q, py_q = quotas.get(rname, (14, 10))
        rsamples, rcalib = _collect_repo_samples(rname, rpath, max_md_sections=md_q, max_py_files=py_q)
        samples.extend(rsamples)
        calib_parts.extend(rcalib)
        repo_stats[rname] = len(rsamples)

    with train_path.open("w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    calib_text = sanitize_text("\n\n---\n\n".join(calib_parts))
    calib_path.write_text(calib_text + "\n", encoding="utf-8")

    manifest_path = out_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["version"] = "v6"
    manifest["sample_count"] = len(samples)
    manifest["tool_call_samples"] = sum(
        1 for s in samples if any("tool_calls" in m for m in (s.get("messages") or []))
    )
    manifest["repo_breakdown"] = repo_stats
    manifest["recommended_preset"] = "qwen35-4b"
    manifest["train_sha256"] = hashlib.sha256(train_path.read_bytes()).hexdigest()
    manifest["calibration_sha256"] = hashlib.sha256(calib_path.read_bytes()).hexdigest()
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


build_v5_dataset = build_v6_dataset


if __name__ == "__main__":
    print(json.dumps(build_v6_dataset(), indent=2, ensure_ascii=False))
