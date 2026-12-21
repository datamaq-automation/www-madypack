# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_referencias_internas.py
"""Las páginas del sitio no apuntan a archivos locales que no existen (#240, ítem 2, opción C).

Sin Node: `html.parser` de la stdlib lee `href`, `src` y `srcset` de las tres páginas y comprueba
que cada referencia local exista dentro de `frontend/`. Solo lee los archivos: no cambia nada.
Completa la validación de estructura de `test_validacion_html_css.py` (#421).
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "public"
STATIC = RAIZ / "static"
PAGINAS = ["index.html", "404.html", "politica-de-privacidad.html"]
EXTERNAS = ("http:", "https:", "mailto:", "tel:", "#", "data:", "javascript:", "//")
ATRIBUTOS = {"href", "src", "srcset"}


class _Referencias(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.referencias: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for nombre, valor in attrs:
            if nombre not in ATRIBUTOS or not valor:
                continue
            if nombre == "srcset":
                self.referencias += [c.strip().split()[0] for c in valor.split(",") if c.strip()]
            else:
                self.referencias.append(valor.strip())


def referencias_locales(html: str) -> list[str]:
    """Referencias a archivos del sitio, sin consulta ni fragmento. Las externas se ignoran."""
    lector = _Referencias()
    lector.feed(html)
    locales = []
    for ref in lector.referencias:
        if ref.startswith(EXTERNAS) or "'" in ref:  # «'» aparece solo en cadenas de JS en línea
            continue
        ruta = ref.split("#", 1)[0].split("?", 1)[0]
        if ruta:
            locales.append(ruta)
    return locales


def archivo_de(ruta: str) -> Path:
    relativa = ruta.lstrip("/")
    if relativa.startswith("assets/"):
        return STATIC / relativa.removeprefix("assets/")
    return FRONTEND / (
        relativa if relativa and not relativa.endswith("/") else relativa + "index.html"
    )


@pytest.mark.parametrize("pagina", PAGINAS)
def test_las_referencias_locales_existen(pagina: str) -> None:
    html = (FRONTEND / pagina).read_text(encoding="utf-8")
    faltan = sorted({r for r in referencias_locales(html) if not archivo_de(r).is_file()})
    assert not faltan, f"{pagina} apunta a archivos que no existen: {faltan}"


@pytest.mark.parametrize("pagina", PAGINAS)
def test_cada_pagina_tiene_referencias_para_revisar(pagina: str) -> None:
    assert referencias_locales((FRONTEND / pagina).read_text(encoding="utf-8"))


def test_el_chequeo_detecta_y_resuelve_lo_que_debe() -> None:
    html = (
        '<a href="/">x</a><a href="/#cotizar">x</a><a href="https://a.b/c">x</a>'
        '<a href="mailto:a@b.c">x</a><img alt="" src="assets/x.webp?v=__VERSION__" '
        'srcset="assets/a.webp 1x, assets/b.webp 2x"><a href="#arriba">x</a>'
    )
    assert referencias_locales(html) == [
        "/",
        "/",
        "assets/x.webp",
        "assets/a.webp",
        "assets/b.webp",
    ]
    assert archivo_de("/") == FRONTEND / "index.html"
    assert not archivo_de("assets/no-existe.webp").is_file()
