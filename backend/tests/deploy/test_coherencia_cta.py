# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coherencia del modo del CTA entre la página y el backend (scripts/lib/coherencia-cta.sh)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[3] / "scripts" / "lib" / "coherencia-cta.sh"


def _coherencia(config: str, codigo: str) -> tuple[str, str]:
    salida = subprocess.run(
        ["bash", "-c", 'source "$1"; coherencia_cta "$2" "$3"', "_", str(LIB), config, codigo],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.rstrip("\n")
    tipo, _, mensaje = salida.partition("\t")
    return tipo, mensaje


def _config(valor: str, clave: str = "ctaAsistido") -> str:
    return f"window.MP_FORMULARIO = {{\n  turnstileSitekey: 'x',\n  {clave}: '{valor}'\n}};\n"


@pytest.mark.parametrize("clave", ["ctaAsistido", "ctaFiltro"])
@pytest.mark.parametrize(("valor", "codigo"), [("true", "405"), ("false", "404")])
def test_coherente_con_la_clave_nueva_o_la_vieja(valor: str, codigo: str, clave: str) -> None:
    tipo, mensaje = _coherencia(_config(valor, clave), codigo)
    es_whatsapp = "false" if valor == "true" else "true"
    assert tipo == "ok" and f"ES_WHATSAPP={es_whatsapp}" in mensaje


@pytest.mark.parametrize(("valor", "codigo"), [("true", "404"), ("false", "405")])
def test_incoherente_dice_que_se_activan_juntas(valor: str, codigo: str) -> None:
    tipo, mensaje = _coherencia(_config(valor), codigo)
    assert tipo == "falla" and "incoherente" in mensaje and "juntas" in mensaje


@pytest.mark.parametrize("codigo", ["", "200", "403", "500"])
def test_un_codigo_inesperado_es_una_falla(codigo: str) -> None:
    tipo, mensaje = _coherencia(_config("false"), codigo)
    assert tipo == "falla" and "GET /api/consultas" in mensaje


def test_un_release_anterior_sin_la_clave_no_se_compara() -> None:
    tipo, mensaje = _coherencia("window.MP_FORMULARIO = { turnstileSitekey: 'x' };", "404")
    assert tipo == "info" and "anterior" in mensaje


@pytest.mark.parametrize(
    ("config", "comodin"),
    [
        ("ctaAsistido: '__CTA_ASISTIDO__'", "__CTA_ASISTIDO__"),
        ("ctaFiltro: '__CTA_FILTRO__'", "__CTA_FILTRO__"),
    ],
)
def test_un_comodin_sin_reemplazar_es_una_falla(config: str, comodin: str) -> None:
    tipo, mensaje = _coherencia(config, "404")
    assert tipo == "falla" and comodin in mensaje
