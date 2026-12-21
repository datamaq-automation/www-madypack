# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_lint_html_modos.py
"""htmlhint por modo del CTA (#240, ítem 2): lo publicado en cada modo, bien cerrado."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from tools import lint_html_inline as base
from tools import lint_html_modos as herramienta

HAY_HTMLHINT = shutil.which("node") is not None and herramienta.HTMLHINT.exists()


@pytest.mark.skipif(not HAY_HTMLHINT, reason="falta Node o 'npm ci' en la raíz")
@pytest.mark.skipif(shutil.which("awk") is None, reason="awk no está instalado")
def test_las_paginas_publicas_pasan_htmlhint_en_cada_modo() -> None:
    assert herramienta.main() == 0


@pytest.mark.skipif(not HAY_HTMLHINT, reason="falta Node o 'npm ci' en la raíz")
@pytest.mark.skipif(shutil.which("awk") is None, reason="awk no está instalado")
def test_una_etiqueta_sin_cerrar_en_una_pagina_falla(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cuerpo = (
        '<!DOCTYPE html>\n<html lang="es"><head><title>x</title></head>\n<body>{}</body></html>\n'
    )
    (tmp_path / "index.html").write_text(
        cuerpo.format("<div><span>abierto</div>"), encoding="utf-8"
    )
    for nombre in ("404.html", "politica-de-privacidad.html"):
        (tmp_path / nombre).write_text(cuerpo.format("<p>bien</p>"), encoding="utf-8")
    monkeypatch.setattr(base, "FRONTEND", tmp_path)
    assert herramienta.main() == 1
