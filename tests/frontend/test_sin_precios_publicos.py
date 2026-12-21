# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_sin_precios_publicos.py
"""Garantía (decisión del dueño, 29/11/2026): el sitio no muestra precios, solo cotización.

Revisa lo que el sitio publica como texto: HTML, sitemap, robots, manifest y JSON-LD.
Ninguno tiene «$ número»,
«desde $», «ARS número» ni campo de precio (price, priceCurrency, offers). El precio sale solo en la
cotización (neto, IVA y total). Los datos de ejemplo son ficticios.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "public"
EXTENSIONES = {".html", ".xml", ".txt", ".webmanifest", ".json"}

PATRONES_DE_PRECIO = [
    re.compile(r"\$\s*\d"),  # «$ 1.000», «$1000»
    re.compile(r"(?i)\bdesde\s+\$"),  # «desde $»
    re.compile(r"\bARS\s*\d"),  # «ARS 1000»
    re.compile(r'"price(Currency|Specification)?"\s*:'),  # JSON-LD
    re.compile(r'"offers"\s*:'),  # JSON-LD
    re.compile(r"(?i)precio[s]?\s*(por|:)\s*(bolsa|medida|unidad|u\.)"),  # «precio por bolsa»
]


def _publicos() -> list[Path]:
    archivos = [p for p in FRONTEND.rglob("*") if p.is_file() and p.suffix in EXTENSIONES]
    assert archivos, "no hay archivos públicos para revisar: revisar la ruta del test"
    return sorted(archivos)


@pytest.mark.parametrize("ruta", _publicos(), ids=lambda p: str(p.relative_to(FRONTEND)))
def test_ningun_archivo_publico_muestra_un_precio(ruta: Path) -> None:
    texto = ruta.read_text(encoding="utf-8", errors="replace")
    hallazgos = [m.group(0) for patron in PATRONES_DE_PRECIO for m in patron.finditer(texto)]
    assert not hallazgos, f"{ruta.name} expone un precio: {hallazgos[:3]}"


def test_el_patron_no_marca_la_cantidad_minima_ni_el_envio() -> None:
    # Ejemplo ficticio: «desde 5.000 u.» es una cantidad, no un precio.
    ejemplo = "Envío gratis a AMBA desde 5.000 u. Mínimo 1.000 unidades."
    assert not any(p.search(ejemplo) for p in PATRONES_DE_PRECIO)


def test_el_patron_si_marca_un_precio_de_ejemplo() -> None:
    # Ejemplo ficticio: «$ 1.234» y «desde $ 500» deben marcarse.
    for ejemplo in ("Bolsa a $ 1.234", "desde $ 500 la unidad"):
        assert any(p.search(ejemplo) for p in PATRONES_DE_PRECIO), ejemplo
