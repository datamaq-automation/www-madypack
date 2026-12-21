# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_css.py
"""Reglas de CSS plano sobre `static/css/`, `templates/sitio/` y `public/`."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CSS_DIR = RAIZ / "static" / "css"
COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(")
DARK_MODE = re.compile(r"prefers-color-scheme|data-theme")


def test_colores_y_modo_oscuro_solo_en_tokens() -> None:
    for hoja in sorted(CSS_DIR.glob("*.css")):
        if hoja.name == "tokens.css":
            continue
        sin_comentarios = re.sub(
            r"/\*.*?\*/", "", hoja.read_text(encoding="utf-8"), flags=re.DOTALL
        )
        assert not COLOR_LITERAL.search(sin_comentarios), f"color literal en {hoja.name}"
        assert not DARK_MODE.search(sin_comentarios), f"modo oscuro fuera de tokens: {hoja.name}"


def test_hojas_css_bajo_400_lineas_efectivas() -> None:
    for hoja in sorted(CSS_DIR.glob("*.css")):
        texto = re.sub(r"/\*.*?\*/", "", hoja.read_text(encoding="utf-8"), flags=re.DOTALL)
        efectivas = [linea for linea in texto.splitlines() if linea.strip()]
        assert len(efectivas) <= 400, f"{hoja.name} tiene {len(efectivas)} líneas efectivas"


def test_breakpoints_declarados_y_sin_hojas_muertas() -> None:
    tokens = (CSS_DIR / "tokens.css").read_text(encoding="utf-8")
    m = re.search(r"/\*\s*breakpoints:\s*([^*]+)\*/", tokens)
    assert m is not None, "tokens.css debe declarar /* breakpoints: ... */"
    declarados = set(m.group(1).split())

    html_total = "\n".join(
        p.read_text(encoding="utf-8") for p in (RAIZ / "public").glob("*.html")
    ) + "\n".join(
        p.read_text(encoding="utf-8") for p in (RAIZ / "templates" / "sitio").rglob("*.j2")
    )
    for hoja in sorted(CSS_DIR.glob("*.css")):
        assert f"css/{hoja.name}" in html_total, f"hoja CSS sin enlazar: {hoja.name}"
        if hoja.name == "tokens.css":
            continue
        for ancho in re.findall(
            r"@media\s*\(\s*(?:max|min)-width:\s*(\d+px)\s*\)", hoja.read_text()
        ):
            assert ancho in declarados, f"breakpoint {ancho} no declarado en {hoja.name}"


def test_sin_etiquetas_style_en_sitio_ni_public() -> None:
    for archivo in [
        *(RAIZ / "templates" / "sitio").rglob("*.j2"),
        *(RAIZ / "public").glob("*.html"),
    ]:
        assert "<style" not in archivo.read_text(encoding="utf-8").lower(), archivo.name
