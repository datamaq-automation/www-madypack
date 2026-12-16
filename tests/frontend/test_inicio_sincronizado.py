# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verifica que `public/index.html` coincida byte a byte con `templates/pages/inicio.html.j2`."""

from __future__ import annotations

from infrastructure.operacion import generar_sitio as gen


def test_index_html_esta_sincronizado_byte_a_byte() -> None:
    actual = gen.RUTA_INICIO_POR_DEFECTO.read_text(encoding="utf-8")
    esperado = gen.renderizar(gen.PAGINA_INICIO)
    assert actual == esperado, (
        "public/index.html difiere de templates/pages/inicio.html.j2. "
        "Regenerar con: PYTHONPATH=src .venv/bin/python -m infrastructure.operacion.generar_sitio"
    )


def test_cli_verificar_inicio_pasa() -> None:
    assert gen.main(["--verificar"]) == 0
