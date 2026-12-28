# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_resenas.py
"""Sección de reseñas oculta hasta tener reseñas reales (decisión del dueño, Issue #28).

Mientras esté oculta, el script no pide /api/resenas, que todavía no existe.
"""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")
OPINIONES_JS = (RAIZ_REPO / "static" / "js" / "opiniones" / "opiniones.js").read_text(
    encoding="utf-8"
)


def test_la_seccion_de_resenas_esta_oculta() -> None:
    assert 'id="opiniones" aria-labelledby="mp-testimonios-title" hidden>' in HTML


def test_el_script_no_pide_resenas_con_la_seccion_oculta() -> None:
    assert "box.closest('[hidden]')" in OPINIONES_JS
