# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas unitarias para `infrastructure.plantillas` y `cli.generar_sitio`."""

from __future__ import annotations

from pathlib import Path

from infrastructure.cli import generar_sitio as cli
from infrastructure.plantillas import entorno, sitio


def test_renderiza_plantilla_hija_sobre_base(tmp_path: Path) -> None:
    plantillas = tmp_path / "templates"
    (plantillas / "pages").mkdir(parents=True)
    (plantillas / "base.html.j2").write_text(
        "<html>{% block contenido %}{% endblock %}</html>", encoding="utf-8"
    )
    (plantillas / "pages" / "demo.html.j2").write_text(
        '{% extends "base.html.j2" %}{% block contenido %}<p>{{ titulo }}</p>{% endblock %}',
        encoding="utf-8",
    )

    html = entorno.renderizar("pages/demo.html.j2", {"titulo": "Hola"}, raiz_plantillas=plantillas)
    assert html == "<html><p>Hola</p></html>"


def test_pagina_y_generar_todas(tmp_path: Path) -> None:
    plantillas = tmp_path / "templates"
    plantillas.mkdir(parents=True)
    (plantillas / "demo.html.j2").write_text(
        "<!DOCTYPE html>\n"
        "<!-- GENERADO desde templates/{{ plantilla_origen }}: no editar -->\n"
        "<main>ok</main>\n",
        encoding="utf-8",
    )
    destino = tmp_path / "salida.html"
    pagina = sitio.Pagina("demo.html.j2", destino, lambda: {"plantilla_origen": "demo.html.j2"})

    html = sitio.renderizar_pagina(pagina, raiz_plantillas=plantillas)
    destino.write_text(html, encoding="utf-8")
    assert "<!-- GENERADO desde templates/demo.html.j2: no editar -->" in destino.read_text(
        encoding="utf-8"
    )


def test_base_html_j2_existe_y_es_valida() -> None:
    html = entorno.renderizar(
        "sitio/base.html.j2",
        {"plantilla_origen": "sitio/base.html.j2"},
        globales={"mapa_modulos_js": sitio.mapa_de_modulos_js},
    )
    assert "<!DOCTYPE html>" in html
    assert "<!-- GENERADO desde templates/sitio/base.html.j2: no editar -->" in html
    assert '<main id="contenido"' in html
    assert '<footer class="mp-footer">' in html


def test_cli_verificar_paginas() -> None:
    assert cli.main(["--verificar"]) == 0
