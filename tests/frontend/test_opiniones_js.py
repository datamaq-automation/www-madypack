# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_opiniones_js.py
"""Pruebas unitarias en Node para la lógica pura de `static/js/opiniones/dominio.js`."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
DOMINIO = (RAIZ_REPO / "static" / "js" / "opiniones" / "dominio.js").as_uri()
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")


def _correr_node(script: str) -> Any:
    assert NODE is not None
    res = subprocess.run(
        [NODE, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)


def test_normalizar_estrellas_acota_entre_0_y_5() -> None:
    salida = _correr_node(
        f"""
        import {{ normalizarEstrellas }} from {json.dumps(DOMINIO)};
        console.log(JSON.stringify([
          normalizarEstrellas(-2),
          normalizarEstrellas(3.6),
          normalizarEstrellas(8),
          normalizarEstrellas('invalid'),
        ]));
        """
    )
    assert salida == [0, 4, 5, 0]


def test_filtrar_resenas_validas_filtra_y_limita() -> None:
    salida = _correr_node(
        f"""
        import {{ filtrarResenasValidas }} from {json.dumps(DOMINIO)};
        const datos = {{
          resenas: [
            {{ texto: 'ok1', autor: 'A' }},
            {{ texto: '', autor: 'B' }},
            {{ texto: 'ok2', autor: 'C' }},
            {{ texto: 'ok3', autor: 'D' }},
            {{ texto: 'ok4', autor: 'E' }},
          ],
        }};
        console.log(JSON.stringify(filtrarResenasValidas(datos, 3).map(r => r.autor)));
        """
    )
    assert salida == ["A", "C", "D"]


def test_es_url_segura_solo_acepta_https() -> None:
    salida = _correr_node(
        f"""
        import {{ esUrlSegura }} from {json.dumps(DOMINIO)};
        console.log(JSON.stringify([
          esUrlSegura('https://maps.google.com/x'),
          esUrlSegura('http://maps.google.com/x'),
          esUrlSegura('javascript:alert(1)'),
          esUrlSegura(null),
        ]));
        """
    )
    assert salida == [True, False, False, False]
