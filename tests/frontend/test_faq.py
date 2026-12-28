# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_faq.py
"""Las FAQ visibles y el FAQPage del JSON-LD dicen lo mismo (requisito de Google)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")


def _faq_jsonld() -> list[tuple[str, str]]:
    for bloque in re.findall(r'<script type="application/ld\+json">(.*?)</script>', HTML, re.S):
        datos = json.loads(bloque)
        if datos.get("@type") == "FAQPage":
            return [(p["name"], p["acceptedAnswer"]["text"]) for p in datos["mainEntity"]]
    raise AssertionError("falta el FAQPage")


def _faq_visible() -> list[tuple[str, str]]:
    patron = r"<summary>(.*?)</summary>\s*<p>(.*?)</p>"
    return [(html.unescape(q), html.unescape(a)) for q, a in re.findall(patron, HTML, re.S)]


def test_el_faqpage_coincide_con_el_texto_visible() -> None:
    assert _faq_jsonld() == _faq_visible()


def test_las_faq_no_publican_precios() -> None:
    # Hasta que la lista de Xubio tenga precios reales no se publica ninguna cifra en pesos.
    assert not any("$" in a for _, a in _faq_visible())
