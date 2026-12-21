# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_versiones_modulos_js.py
"""Todo import relativo de static/js resuelve a un módulo con ?v=__VERSION__ en el import map.

Staging (316e888): asistente.js se cargaba con ?v=<commit>, pero los módulos que importa iban sin
versión. Un navegador con copia vieja de whatsapp-madybot.js dejaba el chat sin abrir. Esta prueba
falla si un import relativo queda fuera del mapa o sin versión, en el HTML que se sirve.
"""

from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path

import pytest
from src.infrastructure.plantillas.sitio import PAGINAS, renderizar_pagina

RAIZ = Path(__file__).resolve().parents[2]
RAIZ_JS = RAIZ / "static" / "js"
IMPORT_RELATIVO = re.compile(r"""(?:from|import)\s*\(?\s*['"](\.{1,2}/[^'"]+)['"]""")
BLOQUE_IMPORTMAP = re.compile(r'<script type="importmap">(.*?)</script>', re.DOTALL)


def _mapa_servido() -> dict[str, str]:
    html = renderizar_pagina(PAGINAS[0])
    bloque = BLOQUE_IMPORTMAP.search(html)
    assert bloque, "la portada no tiene import map"
    mapa: dict[str, str] = json.loads(bloque.group(1))["imports"]
    return mapa


def _imports_sin_version() -> list[str]:
    mapa = _mapa_servido()
    sin_version: list[str] = []
    for modulo in sorted(RAIZ_JS.rglob("*.js")):
        origen = "/assets/js/" + modulo.relative_to(RAIZ_JS).as_posix()
        for relativo in IMPORT_RELATIVO.findall(modulo.read_text(encoding="utf-8")):
            destino = posixpath.normpath(posixpath.join(posixpath.dirname(origen), relativo))
            if mapa.get(destino) != destino + "?v=__VERSION__":
                sin_version.append(f"{origen} -> {destino}")
    return sin_version


def test_todo_import_relativo_de_static_js_tiene_version_en_el_import_map() -> None:
    assert _imports_sin_version() == []


def test_los_modulos_de_la_portada_van_con_version() -> None:
    html = renderizar_pagina(PAGINAS[0])
    sin_version = [
        src
        for src in re.findall(r'<script type="module" src="([^"]+)"', html)
        if "?v=__VERSION__" not in src
    ]
    assert sin_version == []


def test_la_regla_detecta_un_import_sin_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Árbol sintético: un módulo que importa a otro que no está en el mapa.
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.js").write_text("import { y } from '../b/y.js';\n", encoding="utf-8")
    monkeypatch.setattr("tests.frontend.test_versiones_modulos_js.RAIZ_JS", tmp_path)
    assert _imports_sin_version() == ["/assets/js/a/x.js -> /assets/js/b/y.js"]
