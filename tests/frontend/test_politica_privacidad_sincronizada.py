# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_politica_privacidad_sincronizada.py
"""Verifica que `public/politica-de-privacidad.html` esté sincronizado con su YAML y plantilla."""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.cli import generar_sitio as cli
from src.infrastructure.plantillas.sitio import PAGINAS, Pagina, renderizar_pagina


def test_politica_privacidad_html_esta_sincronizada() -> None:
    politica = PAGINAS[1]
    actual = politica.salida.read_text(encoding="utf-8")
    assert actual == renderizar_pagina(politica), (
        "public/politica-de-privacidad.html difiere de su YAML/plantilla. "
        "Regenerar con: PYTHONPATH=src .venv/bin/python -m infrastructure.cli.generar_sitio"
    )


def test_cli_verificar_detecta_desfase_en_tmp(tmp_path: Path) -> None:
    politica = PAGINAS[1]
    salida = tmp_path / "politica-de-privacidad.html"
    copia = Pagina(politica.plantilla, salida, politica.cargar_datos)
    cli.generar_todas((copia,))
    assert cli.verificar_todas((copia,)) == []

    salida.write_text("<html>desactualizado</html>", encoding="utf-8")
    assert cli.verificar_todas((copia,)) == [copia]
