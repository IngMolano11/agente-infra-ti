"""Pruebas unitarias de la rúbrica automática de comparación (`scripts/compare_models.py`)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path("scripts").resolve()))

from compare_models import score_response  # noqa: E402


def test_rubric_perfect_conceptual_response() -> None:
    allowed = {"[NIST CSF 2.0, CSF Functions, p. 10]"}
    answer = (
        "**Respuesta:**\n"
        "Las funciones GOVERN, IDENTIFY, PROTECT y DETECT se abordan de manera continua y concurrente.\n\n"
        "**Fundamento del corpus:**\n"
        "- Las funciones del marco deben ejecutarse de forma simultánea y continua. [NIST CSF 2.0, CSF Functions, p. 10]\n\n"
        "**Fuentes citadas:**\n"
        "- [NIST CSF 2.0, CSF Functions, p. 10]"
    )
    sc = score_response("CONCEPTUAL", answer, allowed, None)
    assert sc.formato == 2
    assert sc.estructura == 2
    assert sc.herramienta is None
    assert sc.citacion == 2


def test_rubric_penalizes_hallucinated_citation() -> None:
    allowed = {"[NIST CSF 2.0, CSF Functions, p. 10]"}
    answer = (
        "**Respuesta:**\nTexto.\n\n"
        "**Fundamento del corpus:**\n- Afirmación [Libro Inventado, p. 99]\n\n"
        "**Fuentes citadas:**\n- [Libro Inventado, p. 99]"
    )
    sc = score_response("CONCEPTUAL", answer, allowed, None)
    assert sc.citacion == 0


def test_rubric_tool_ok_and_tool_error() -> None:
    tool_ok = {
        "ok": True,
        "tool_name": "subnets",
        "data": {
            "cidr": "172.24.48.128/26",
            "network_address": "172.24.48.128",
            "broadcast_address": "172.24.48.191",
            "usable_hosts": 62,
        },
    }
    good_calc = (
        "**Resultado del cálculo:**\n"
        "- Red: 172.24.48.128/26 (`172.24.48.128`), broadcast `172.24.48.191`, hosts útiles: 62.\n\n"
        "**Detalle técnico:**\n"
        "- Herramienta: `subnets` (`inspect`)."
    )
    sc_ok = score_response("CALCULO", good_calc, set(), tool_ok)
    assert sc_ok.formato == 2
    assert sc_ok.herramienta == 2

    tool_err = {
        "ok": False,
        "tool_name": "subnets",
        "error": {"code": "INVALID_NETWORK", "message": "Prefijo /33 inválido."},
    }
    good_err = (
        "**No se pudo completar el cálculo:**\n"
        "- Herramienta: `subnets`\n- Motivo: Prefijo /33 inválido.\n\n"
        "**Dato requerido:**\nProporciona un prefijo válido entre /0 y /32, p. ej. 192.168.88.0/24."
    )
    sc_err = score_response("CALCULO", good_err, set(), tool_err)
    assert sc_err.formato == 2
    assert sc_err.herramienta == 2
