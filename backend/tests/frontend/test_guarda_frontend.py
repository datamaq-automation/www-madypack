# SPDX-License-Identifier: AGPL-3.0-or-later
"""Guarda: el frontend servido con MADY_CTA_FILTRO=false no cambia sin que se vea en el diff.

La línea base `tests/frontend_baseline.json` guarda un SHA-256 por archivo de `frontend/` (HTML
resuelto en modo «original» con el awk del instalador). Un trabajo solo de backend no la toca; un
cambio de frontend la hace fallar hasta que se regenere a propósito. El modo `true` no entra.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "backend"))

from tools import huella_frontend as hf  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("awk") is None, reason="awk no está instalado")


def test_el_frontend_servido_coincide_con_la_linea_base() -> None:
    esperada = json.loads(hf.BASE.read_text(encoding="utf-8"))
    dif = hf.diferencias(esperada, hf.huella())
    assert not dif, (
        "El frontend servido (modo original, lo que ve el público) cambió:\n"
        + "\n".join(dif)
        + "\nSi es a propósito, regenerá la línea base y revisá su diff en el PR:\n"
        "  python backend/tools/huella_frontend.py --actualizar"
    )


def test_los_archivos_solo_del_modo_filtro_no_entran_en_la_huella() -> None:
    claves = hf.huella().keys()
    assert not [k for k in claves if k.startswith(hf.SOLO_MODO_FILTRO)]
    assert "index.html" in claves


def test_la_huella_resuelve_el_html_en_modo_original(tmp_path: Path) -> None:
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "a.html").write_text("<p>x</p>\n", encoding="utf-8")
    (tmp_path / "frontend" / "b.css").write_text("a{}", encoding="utf-8")
    assert set(hf.huella(tmp_path)) == {"a.html", "b.css"}


def test_diferencias_dice_que_cambio_se_agrego_o_se_quito() -> None:
    dif = hf.diferencias({"a": "1", "b": "1", "c": "1"}, {"a": "2", "b": "1", "d": "1"})
    assert dif == ["  cambió:    a", "  agregado:  d", "  quitado:   c"]
