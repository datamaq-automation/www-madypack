# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lint del JS embebido en el HTML (#240, ítem 2): extracción por modo y reglas de eslint."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tools import lint_html_inline as herramienta

RAIZ = herramienta.RAIZ
ESLINT = RAIZ / "scripts" / "node" / "node_modules" / ".bin" / "eslint"
ESLINT_CONFIG = RAIZ / "scripts" / "node" / "eslint.config.mjs"
HAY_ESLINT = shutil.which("node") is not None and ESLINT.exists()

HTML = """<script type="application/ld+json">{"a": 1}</script>
<script type="importmap">{"imports": {}}</script>
<script src="/x.js"></script>
<script>var comun = 1;</script>
<!-- mp-cta:original -->
<script>var solo_original = 1;</script>
<!-- /mp-cta -->
<!-- mp-cta:filtro -->
<script>var solo_filtro = 1;</script>
<!-- /mp-cta -->
"""


@pytest.mark.skipif(shutil.which("awk") is None, reason="awk no está instalado")
@pytest.mark.parametrize(
    ("modo", "esperado"), [("original", "solo_original"), ("filtro", "solo_filtro")]
)
def test_extrae_solo_el_js_en_linea_del_modo(tmp_path: Path, modo: str, esperado: str) -> None:
    resuelto = herramienta.resolver(HTML, modo, herramienta.programa_awk(), tmp_path)
    cuerpos = "".join(herramienta.bloques_en_linea(resuelto))
    assert "var comun" in cuerpos and esperado in cuerpos
    assert ("solo_filtro" in cuerpos) is (modo == "filtro")
    assert "imports" not in cuerpos and '"a"' not in cuerpos


def _eslint(codigo: str, nombre: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(ESLINT), "-c", str(ESLINT_CONFIG), "--stdin", "--stdin-filename", nombre],
        input=codigo,
        capture_output=True,
        text=True,
        cwd=RAIZ,
        check=False,
    )


@pytest.mark.skipif(not HAY_ESLINT, reason="falta Node o npm ci (ci.sh estricto lo exige)")
def test_la_configuracion_acepta_lo_acordado_y_rechaza_lo_demas() -> None:
    nombre = "frontend/assets/js/_inline/prueba.js"
    aceptado = "try { mpTrack('a'); } catch (e) {}\nmpDebug('b');\n"
    assert _eslint(aceptado, nombre).returncode == 0
    assert _eslint("var sin_uso = 1;\nundefinida();\n", nombre).returncode == 1
    assert _eslint("console.log(1);\n", nombre).returncode == 1


@pytest.mark.skipif(not HAY_ESLINT, reason="falta Node o npm ci (ci.sh estricto lo exige)")
def test_el_js_embebido_del_sitio_pasa_eslint_en_los_dos_modos() -> None:
    assert herramienta.main() == 0
