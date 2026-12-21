# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_coherencia_cta.py
"""Modo del CTA que publica la página (scripts/lib/coherencia-cta.sh)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
LIB = RAIZ / "scripts" / "lib" / "coherencia-cta.sh"


def _coherencia(config: str) -> tuple[str, str]:
    salida = subprocess.run(
        ["bash", "-c", 'source "$1"; coherencia_cta "$2"', "_", str(LIB), config],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.rstrip("\n")
    tipo, _, mensaje = salida.partition("\t")
    return tipo, mensaje


def _config(valor: str, clave: str = "ctaAsistido") -> str:
    return f"window.MP_FORMULARIO = {{\n  turnstileSitekey: 'x',\n  {clave}: '{valor}'\n}};\n"


@pytest.mark.parametrize("clave", ["ctaAsistido", "ctaFiltro"])
@pytest.mark.parametrize(("valor", "es_whatsapp"), [("true", "false"), ("false", "true")])
def test_informa_el_modo_publicado_y_no_lo_compara_con_el_backend(
    valor: str, es_whatsapp: str, clave: str
) -> None:
    tipo, mensaje = _coherencia(_config(valor, clave))
    assert tipo == "info"
    assert f"{clave}={valor}" in mensaje and f"ES_WHATSAPP={es_whatsapp}" in mensaje
    assert "no se verifica desde afuera" in mensaje


@pytest.mark.parametrize(
    ("config", "comodin"),
    [
        ("ctaAsistido: '__CTA_ASISTIDO__'", "__CTA_ASISTIDO__"),
        ("ctaFiltro: '__CTA_FILTRO__'", "__CTA_FILTRO__"),
    ],
)
def test_un_comodin_sin_reemplazar_es_una_falla(config: str, comodin: str) -> None:
    tipo, mensaje = _coherencia(config)
    assert tipo == "falla" and comodin in mensaje


def test_un_release_anterior_sin_la_clave_no_se_compara() -> None:
    tipo, mensaje = _coherencia("window.MP_FORMULARIO = { turnstileSitekey: 'x' };")
    assert tipo == "info" and "anterior" in mensaje


def test_la_verificacion_no_consulta_la_ruta_retirada() -> None:
    texto = (RAIZ / "scripts" / "verificar-sitio.sh").read_text(encoding="utf-8")
    assert "api/consultas" not in texto
