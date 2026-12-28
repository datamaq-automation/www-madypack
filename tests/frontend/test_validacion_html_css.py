# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_validacion_html_css.py
"""Validación mínima de HTML y CSS del frontend, sin dependencias nuevas (#421).

Opción elegida: chequeo con `html.parser` de la stdlib. Cubre lo que más se rompe sin que nadie
lo vea: etiquetas sin cerrar o cerradas de más, `<img>` sin `alt`, `id` repetidos, y llaves o
comentarios desbalanceados en el CSS. No reemplaza a un validador completo del W3C (ver #421).
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.frontend.test_cta_modos import _resolver

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "public"
PAGINAS = ["index.html", "404.html", "politica-de-privacidad.html"]
HOJAS = sorted((RAIZ / "static" / "css").glob("*.css"))

ETIQUETAS_VACIAS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}
CONTENIDO_CRUDO = {"script", "style"}


class _Chequeo(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pila: list[str] = []
        self.errores: list[str] = []
        self.ids: set[str] = set()
        self._crudo: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._crudo:
            return
        atributos = dict(attrs)
        if tag == "img" and "alt" not in atributos:
            self.errores.append(f"<img> sin alt en {self.getpos()}")
        if "id" in atributos:
            id_ = atributos["id"] or ""
            if id_ in self.ids:
                self.errores.append(f"id repetido «{id_}» en {self.getpos()}")
            self.ids.add(id_)
        if tag in CONTENIDO_CRUDO:
            self._crudo = tag
        elif tag not in ETIQUETAS_VACIAS:
            self.pila.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._crudo:
            if tag == self._crudo:
                self._crudo = None
            return
        if tag in ETIQUETAS_VACIAS:
            return
        if self.pila and self.pila[-1] == tag:
            self.pila.pop()
        else:
            self.errores.append(f"cierre </{tag}> sin apertura en {self.getpos()}")


def chequear_html(texto: str) -> list[str]:
    chequeo = _Chequeo()
    chequeo.feed(texto)
    chequeo.close()
    errores = list(chequeo.errores)
    errores += [f"<{t}> sin cerrar" for t in chequeo.pila]
    return errores


def chequear_css(texto: str) -> list[str]:
    sin_comentarios = re.sub(r"/\*.*?\*/", "", texto, flags=re.DOTALL)
    errores: list[str] = []
    if "/*" in sin_comentarios or "*/" in sin_comentarios:
        errores.append("comentario sin cerrar o sin abrir")
    if sin_comentarios.count("{") != sin_comentarios.count("}"):
        errores.append("llaves desbalanceadas")
    if sin_comentarios.count("(") != sin_comentarios.count(")"):
        errores.append("paréntesis desbalanceados")
    return errores


@pytest.mark.parametrize("pagina", PAGINAS)
def test_paginas_html_sin_errores_de_estructura(pagina: str, tmp_path: Path) -> None:
    """Con bloques `mp-cta` el archivo crudo repite etiquetas: se chequea cada modo ya resuelto."""
    texto = (FRONTEND / pagina).read_text(encoding="utf-8")
    if "mp-cta:" not in texto:
        assert chequear_html(texto) == []
        return
    for modo in ("original", "filtro"):
        assert chequear_html(_resolver(modo, tmp_path, FRONTEND / pagina)) == [], modo


@pytest.mark.parametrize("hoja", HOJAS, ids=lambda p: p.name)
def test_hojas_css_balanceadas(hoja: Path) -> None:
    assert chequear_css(hoja.read_text(encoding="utf-8")) == []


def test_hay_hojas_css_para_validar() -> None:
    assert HOJAS, "no se encontraron hojas CSS: revisar la ruta de frontend/assets/css"


def test_el_chequeo_detecta_los_errores_que_debe_detectar() -> None:
    # Prueba del propio chequeo: si deja de detectar esto, la prueba de arriba no vale nada.
    assert chequear_html("<div><p>hola</div>") != []
    assert chequear_html("<div></span></div>") != []
    assert chequear_html('<img src="a.png">') != []
    assert chequear_html('<p id="x"></p><p id="x"></p>') != []
    assert chequear_css("a { color: red; ") != []
    assert chequear_css("a { color: red; } /* sin cerrar") != []


def test_el_chequeo_acepta_html_correcto() -> None:
    bien = (
        '<!DOCTYPE html><html><body><img src="a.png" alt="x">'
        "<script>if (a < b) {}</script></body></html>"
    )
    assert chequear_html(bien) == []
    assert chequear_css("/* c */ a { color: red; }") == []
