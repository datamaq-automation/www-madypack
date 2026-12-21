# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_enlace_cookies.py
"""Aviso de cookies: el enlace a la política tiene texto descriptivo (accesibilidad y SEO)."""

from __future__ import annotations

import re

from src.infrastructure.settings.config import RAIZ_REPO

PORTADA = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")
GENERICOS = {"más información", "ver más", "leer más", "click aquí", "acá", "aquí"}


def test_el_enlace_del_aviso_apunta_a_la_seccion_de_cookies_y_describe_el_destino() -> None:
    enlaces = re.findall(r'<a href="politica-de-privacidad\.html#cookies">([^<]*)</a>', PORTADA)
    assert enlaces == ["Más información sobre cookies"]


def test_ningun_enlace_de_la_portada_tiene_texto_generico() -> None:
    textos = [t.strip().lower() for t in re.findall(r"<a\b[^>]*>([^<]*)</a>", PORTADA)]
    assert not [t for t in textos if t in GENERICOS]


def test_la_seccion_de_destino_existe() -> None:
    politica = (RAIZ_REPO / "public" / "politica-de-privacidad.html").read_text(encoding="utf-8")
    assert 'id="cookies"' in politica
