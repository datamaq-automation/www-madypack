# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_inicio_sincronizado.py
"""Verifica que `public/index.html` coincida byte a byte con su plantilla en `templates/sitio/`."""

from __future__ import annotations

from src.infrastructure.cli import generar_sitio as cli
from src.infrastructure.plantillas.sitio import PAGINAS, renderizar_pagina


def test_index_html_esta_sincronizado_byte_a_byte() -> None:
    inicio = PAGINAS[0]
    actual = inicio.salida.read_text(encoding="utf-8")
    esperado = renderizar_pagina(inicio)
    assert actual == esperado, (
        "public/index.html difiere de su plantilla. "
        "Regenerar con: PYTHONPATH=src .venv/bin/python -m infrastructure.cli.generar_sitio"
    )


def test_cli_verificar_inicio_pasa() -> None:
    assert cli.main(["--verificar"]) == 0
