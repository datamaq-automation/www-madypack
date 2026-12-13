# SPDX-License-Identifier: AGPL-3.0-or-later
"""<title> de la portada: marca, producto y propuesta de valor, coherente con h1 y og:title."""

from __future__ import annotations

import html
import re

from infrastructure.settings.config import RAIZ_REPO

PORTADA = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")


def _unico(patron: str) -> str:
    encontrados = re.findall(patron, PORTADA, flags=re.S)
    assert len(encontrados) == 1, patron
    return html.unescape(re.sub(r"\s+", " ", encontrados[0]).strip())


def test_el_title_nombra_producto_propuesta_y_marca() -> None:
    titulo = _unico(r"<title>(.*?)</title>")
    assert titulo == "Bolsas de papel kraft a precio de fábrica | MadyPack"


def test_el_title_no_se_corta_en_google() -> None:
    assert len(_unico(r"<title>(.*?)</title>")) <= 60


def test_title_h1_y_og_title_comparten_la_propuesta_de_valor() -> None:
    titulo = _unico(r"<title>(.*?)</title>").lower()
    og = _unico(r'<meta property="og:title" content="([^"]*)"').lower()
    h1 = _unico(r"<h1[^>]*>(.*?)</h1>").lower()
    for texto in (titulo, og, h1):
        assert "precio de fábrica" in texto
    assert "madypack" in titulo and "madypack" in og
    assert "bolsas de papel" in titulo and "bolsas de papel" in og and "bolsas de papel" in h1
