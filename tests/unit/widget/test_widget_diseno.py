# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/widget/test_widget_diseno.py
"""El diseño del montaje del widget (`docs/referencia/widget-chatwoot-montaje.js`)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
MONTAJE = RAIZ / "docs" / "referencia" / "widget-chatwoot-montaje.js"
TOKEN = "tokenDePruebaAbc123"


def _correr(expresion: str) -> object:
    if shutil.which("node") is None:
        if os.environ.get("CI") == "true":
            pytest.fail("node no está instalado en CI: estas pruebas no pueden saltearse")
        pytest.skip("node no disponible")
    script = (
        f"import {{ debeMontar, scriptDelSdk }} from '{MONTAJE.as_uri()}';\n"
        f"process.stdout.write(JSON.stringify({expresion}));"
    )
    res = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(res.stdout)


def test_asistido_con_url_y_token_monta() -> None:
    assert _correr(f"debeMontar({{url: 'https://chat.ejemplo.test'}}, '{TOKEN}')") is True


def test_asistido_sin_url_no_monta() -> None:
    assert _correr(f"debeMontar(null, '{TOKEN}')") is False
    assert _correr(f"debeMontar({{url: ''}}, '{TOKEN}')") is False


def test_directo_no_monta_aunque_haya_token() -> None:
    assert _correr(f"debeMontar(null, '{TOKEN}')") is False


def test_sin_token_o_con_token_invalido_no_monta() -> None:
    assert _correr("debeMontar({url: 'https://chat.ejemplo.test'}, '')") is False
    assert _correr("debeMontar({url: 'https://chat.ejemplo.test'}, '<script>x</script>')") is False


def test_el_script_del_sdk_se_arma_sin_barra_doble() -> None:
    assert (
        _correr("scriptDelSdk('https://chat.ejemplo.test/')")
        == "https://chat.ejemplo.test/packs/js/sdk.js"
    )
