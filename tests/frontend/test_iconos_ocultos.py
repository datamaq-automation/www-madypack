# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_iconos_ocultos.py
"""El navegador no descarga los íconos de la variante que no se muestra (Issue #138).

Tema: loading="lazy" en los dos íconos del par (uno con display: none no se pide). Tamaño:
<picture>, que elige un solo archivo. El cambio de tema se prueba en js/tema.test.mjs.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PUBLIC = Path(__file__).resolve().parents[2] / "public"


@pytest.mark.parametrize("pagina", ["index.html", "politica-de-privacidad.html"])
def test_los_iconos_de_tema_son_diferidos(pagina: str) -> None:
    html = (PUBLIC / pagina).read_text(encoding="utf-8")
    iconos = re.findall(r'<img [^>]*class="[^"]*mp-only-(?:light|dark)[^>]*>', html)
    assert iconos
    assert [i for i in iconos if 'loading="lazy"' not in i] == []


def test_las_variantes_de_tamano_usan_picture() -> None:
    html = (PUBLIC / "index.html").read_text(encoding="utf-8")
    chicos = re.findall(r"<(\w+) [^>]*assets/icons/[\w-]+-sm\.svg", html)
    assert chicos == ["source"] * 3
