# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_generar_sitio.py
"""Pruebas unitarias para `infrastructure.plantillas` y `cli.generar_sitio`."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.infrastructure.cli import generar_sitio as cli
from src.infrastructure.plantillas import entorno, sitio

from tests.unit.catalogo.vigente import CATALOGO

HOME_MINIMO = """\
meta:
  title: "Título de prueba | MadyPack"
  description: "Pedido mínimo {cantidad_minima} unidades."
  url: "https://madypack.com.ar/"
  og_title: "MadyPack · Prueba"
  og_description: "Descripción de prueba."
"""


def _escribir_home(tmp_path: Path, contenido: str = HOME_MINIMO) -> None:
    (tmp_path / "home.yaml").write_text(contenido, encoding="utf-8")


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
        {
            "plantilla_origen": "sitio/base.html.j2",
            "meta": {
                "title": "Título de prueba | MadyPack",
                "description": "Descripción de prueba.",
                "url": "https://madypack.com.ar/",
                "og_title": "MadyPack · Prueba",
                "og_description": "Descripción de prueba.",
            },
        },
        globales=sitio.globales_del_sitio(),
    )
    assert "<!DOCTYPE html>" in html
    assert "<!-- GENERADO desde templates/sitio/base.html.j2: no editar -->" in html
    assert '<main id="contenido"' in html
    assert '<footer class="mp-footer">' in html


def test_cli_verificar_paginas() -> None:
    assert cli.main(["--verificar"]) == 0


def test_miles_escribe_el_punto_de_miles() -> None:
    assert [sitio.miles(n) for n in (999, 1000, 2500000)] == ["999", "1.000", "2.500.000"]


def test_una_tarjeta_con_un_dato_fuera_de_catalogo_no_se_genera(tmp_path: Path) -> None:
    (tmp_path / "catalog-cards.yaml").write_text(
        "tarjetas:\n  - {papel: Papel inventado, manija: Con manija, logo: ''}\n", encoding="utf-8"
    )
    _escribir_home(tmp_path)
    with pytest.raises(ValueError, match="papel fuera de catálogo"):
        sitio.cargar_datos_inicio(tmp_path)


def test_las_preguntas_toman_el_minimo_del_catalogo(tmp_path: Path) -> None:
    (tmp_path / "faq.yaml").write_text(
        "preguntas:\n  - {pregunta: a, respuesta: 'Desde {cantidad_minima}.'}\n", encoding="utf-8"
    )
    _escribir_home(tmp_path)
    minimo = sitio.miles(CATALOGO.cantidad_minima)
    assert sitio.cargar_datos_inicio(tmp_path)["preguntas"][0]["respuesta"] == f"Desde {minimo}."
