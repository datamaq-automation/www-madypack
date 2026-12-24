# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_catalogo_angosto.py
"""El catálogo entra en pantallas de 320 y 360 px sin desplazar la página de costado (#504).

Con `1fr` la columna no baja del ancho mínimo de la tarjeta (349 px). Con `minmax(0, 1fr)` solo, la
tarjeta entra pero recorta el texto: la foto tiene que ceder lugar.
"""

from __future__ import annotations

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[2] / "static" / "css" / "componentes.css"


def _celular() -> str:
    """El bloque de 639 px que tiene las reglas del catálogo."""
    bloques = re.split(r"(?=^@media )", CSS.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return next(
        b for b in bloques if b.startswith("@media (max-width: 639px)") and ".mp-catalog__grid" in b
    )


def _regla(selector: str) -> str:
    encontrada = re.search(rf"^\s*{re.escape(selector)} {{([^}}]*)}}", _celular(), re.MULTILINE)
    assert encontrada, f"falta {selector} en el bloque de 639 px"
    return encontrada.group(1)


def test_la_columna_puede_ser_mas_angosta_que_la_tarjeta() -> None:
    assert "grid-template-columns: minmax(0, 1fr)" in _regla(".mp-catalog__grid")


def test_la_foto_cede_lugar_y_el_texto_no_se_recorta() -> None:
    assert "flex-shrink: 1" in _regla(".mp-card__media")
    assert "min-width: min-content" in _regla(".mp-card__body")
