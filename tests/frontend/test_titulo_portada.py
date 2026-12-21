# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_titulo_portada.py
"""Reglas sobre los textos de <head> de la portada (data/sitio/home.yaml).

No fijan el texto: cambiar el título o la descripción no obliga a tocar esta prueba. Lo que
cuidan es que la página siga teniendo marca, largo razonable y una canónica coherente.
"""

from __future__ import annotations

import html
import re

from src.infrastructure.settings.config import RAIZ_REPO

PORTADA = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")


def _unico(patron: str) -> str:
    encontrados = re.findall(patron, PORTADA, flags=re.S)
    assert len(encontrados) == 1, patron
    return html.unescape(re.sub(r"\s+", " ", encontrados[0]).strip())


def test_el_title_esta_presente_con_la_marca_y_largo_razonable() -> None:
    titulo = _unico(r"<title>(.*?)</title>")
    assert "MadyPack" in titulo
    assert 20 <= len(titulo) <= 60


def test_la_descripcion_esta_presente_y_tiene_largo_razonable() -> None:
    descripcion = _unico(r'<meta name="description" content="([^"]*)"')
    assert 50 <= len(descripcion) <= 250


def test_la_canonica_y_og_url_coinciden_y_apuntan_al_dominio() -> None:
    canonica = _unico(r'<link rel="canonical" href="([^"]*)"')
    og_url = _unico(r'<meta property="og:url" content="([^"]*)"')
    assert canonica == og_url == "https://madypack.com.ar/"


def test_og_title_tiene_la_marca() -> None:
    assert "MadyPack" in _unico(r'<meta property="og:title" content="([^"]*)"')
