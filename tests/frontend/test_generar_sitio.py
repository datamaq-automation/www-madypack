# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas unitarias para el generador estático `infrastructure.operacion.generar_sitio`."""

from __future__ import annotations

from pathlib import Path

from infrastructure.operacion import generar_sitio as gen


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

    html = gen.renderizar(
        "pages/demo.html.j2", datos={"titulo": "Hola"}, raiz_plantillas=plantillas
    )
    assert html == "<html><p>Hola</p></html>"


def test_generar_escribe_destino(tmp_path: Path) -> None:
    plantillas = tmp_path / "templates"
    (plantillas / "pages").mkdir(parents=True)
    (plantillas / "demo.html.j2").write_text("<main>ok</main>\n", encoding="utf-8")
    destino = tmp_path / "salida.html"

    gen.generar(destino=destino, pagina="demo.html.j2", raiz_plantillas=plantillas)
    assert destino.read_text(encoding="utf-8") == "<main>ok</main>\n"


def test_base_html_j2_existe_y_es_valida() -> None:
    html = gen.renderizar("base.html.j2")
    assert "<!DOCTYPE html>" in html
    assert '<main id="contenido"' in html
    assert '<footer class="mp-footer">' in html


def test_cli_genera_y_verifica_base(tmp_path: Path) -> None:
    salida = tmp_path / "base.html"
    assert gen.main(["--pagina", "base.html.j2", "--salida", str(salida)]) == 0
    assert gen.main(["--pagina", "base.html.j2", "--salida", str(salida), "--verificar"]) == 0
    salida.write_text("<html>viejo</html>", encoding="utf-8")
    assert gen.main(["--pagina", "base.html.j2", "--salida", str(salida), "--verificar"]) == 1
