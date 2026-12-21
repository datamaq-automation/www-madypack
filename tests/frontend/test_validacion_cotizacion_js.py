# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_validacion_cotizacion_js.py
"""Pruebas unitarias en Node para `static/js/cotizacion/validacion.js`."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
VALIDACION = (RAIZ_REPO / "static" / "js" / "cotizacion" / "validacion.js").as_uri()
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


def test_resumir_pedido_calcula_total_tipos_y_minimo() -> None:
    salida = _correr_node(
        f"""
        import {{ resumirPedido }} from {json.dumps(VALIDACION)};
        console.log(JSON.stringify([
          resumirPedido(['400', '0', '600'], 1000),
          resumirPedido(['500', ''], 1000),
        ]));
        """
    )
    assert salida == [
        {"total": 1000, "tipos": 2, "cumpleMinimo": True},
        {"total": 500, "tipos": 1, "cumpleMinimo": False},
    ]


def test_construir_origen_extrae_utm_y_filtra_referrer_propio() -> None:
    salida = _correr_node(
        f"""
        import {{ construirOrigen }} from {json.dumps(VALIDACION)};
        console.log(JSON.stringify([
          construirOrigen(
            '/x', '?utm_source=google&gclid=123',
            'https://google.com/search', 'madypack.com.ar'
          ),
          construirOrigen('/x', '', 'https://madypack.com.ar/otra', 'madypack.com.ar'),
        ]));
        """
    )
    assert salida[0]["utm_source"] == "google"
    assert salida[0]["gclid"] == "123"
    assert salida[0]["referrer"] == "google.com"
    assert salida[1]["referrer"] == ""


def test_es_clave_turnstile_valida() -> None:
    salida = _correr_node(
        f"""
        import {{ esClaveTurnstileValida }} from {json.dumps(VALIDACION)};
        console.log(JSON.stringify([
          esClaveTurnstileValida('1x00000000000000000000AA'),
          esClaveTurnstileValida('__TURNSTILE_SITEKEY__'),
          esClaveTurnstileValida(''),
        ]));
        """
    )
    assert salida == [True, False, False]
