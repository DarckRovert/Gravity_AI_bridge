"""Gravity AI — Guardrails deterministas anti-alucinación para respuestas de modelos locales."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

_CANONICAL_RUC = "20536779320"
_CANONICAL_EMAIL = "gvega@vegaysanchez.com"
_CANONICAL_PHONE = "+51 997 754 542"

_FAKE_RUC_PATTERNS = [
    re.compile(r"\b20534107234\b"),
    re.compile(r"\b20511445301\b"),
    re.compile(r"\b20538917320\b"),
]

_FAKE_EMAIL_PATTERNS = [
    re.compile(r"\binfo@vegaysanchez\.com\b", re.IGNORECASE),
    re.compile(r"\bsgve@vegaysanchez\.com\b", re.IGNORECASE),
    re.compile(r"\bsoporte@vegaysanchez\.com\b", re.IGNORECASE),
]

_FAKE_PHONE_PATTERNS = [
    re.compile(r"\+51\s*987\s*098\s*179"),
]

_UNVERIFIED_CLAIM_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"Av\.\s*1201[^\n.;]*", re.IGNORECASE), "[DATO NO VERIFICADO: consultar firm_profile.json]"),
    (re.compile(r"Av\.\s*del\s*Libertador\s*8310[^\n.;]*", re.IGNORECASE), "[DATO NO VERIFICADO: consultar firm_profile.json]"),
    (re.compile(r"\bG-12345678\b", re.IGNORECASE), "[DATO NO VERIFICADO: consultar firm_profile.json]"),
    (re.compile(r"\bREPEV-12345-SBS\b", re.IGNORECASE), "[DATO NO VERIFICADO: consultar firm_profile.json]"),
    (re.compile(r"\b00023-A\b", re.IGNORECASE), "[DATO NO VERIFICADO: consultar firm_profile.json]"),
]

_FORBIDDEN_TERMS: List[Tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bTerminales\s+Zebra\b", re.IGNORECASE), "computadoras portátiles / laptops", "terminología_zebra"),
]


def sanitize_and_verify_response(text: str) -> Dict[str, Any]:
    """Corrige de forma determinista alucinaciones corporativas y terminología prohibida."""
    if not text:
        return {"text": text, "violations": [], "modified": False}

    cleaned = text
    violations: List[str] = []

    for pat in _FAKE_RUC_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub(_CANONICAL_RUC, cleaned)
            violations.append("ruc_alucinado_corregido")

    for pat in _FAKE_EMAIL_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub(_CANONICAL_EMAIL, cleaned)
            violations.append("correo_alucinado_corregido")

    for pat in _FAKE_PHONE_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub(_CANONICAL_PHONE, cleaned)
            violations.append("telefono_alucinado_corregido")

    for pat, repl in _UNVERIFIED_CLAIM_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub(repl, cleaned)
            violations.append("dato_privado_no_verificado_bloqueado")

    for pat, repl, tag in _FORBIDDEN_TERMS:
        if pat.search(cleaned):
            cleaned = pat.sub(repl, cleaned)
            violations.append(tag)

    return {
        "text": cleaned,
        "violations": sorted(set(violations)),
        "modified": bool(violations),
    }
