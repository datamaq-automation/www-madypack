# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_cta_modo_js.py
"""Filtro del CTA (#474, #475): formulario-config.js es el único punto de lectura y lo normaliza.

Se ejecuta el archivo real del repo con Node (vm), con un `document` mínimo; sin navegador.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
CONFIG = RAIZ_REPO / "static" / "js" / "formulario-config.js"
NODE = shutil.which("node")

RUNNER = r"""
const vm = require('node:vm');
const fs = require('node:fs');
const marca = "'__CTA_FILTRO__'";
const fuente = fs.readFileSync(process.argv[1], 'utf8').replace(marca, process.argv[2]);
const atributos = {};
const raiz = { setAttribute: (k, v) => { atributos[k] = v; } };
const contexto = { document: { documentElement: raiz } };
contexto.window = contexto;
vm.createContext(contexto);
vm.runInContext(fuente, contexto);
process.stdout.write(JSON.stringify({ filtro: contexto.MP_CTA_FILTRO, atributos }));
"""

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")


def _modo(literal: str) -> dict[str, Any]:
    salida = subprocess.run(
        [NODE or "node", "-e", RUNNER, str(CONFIG), literal],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout)
    return resultado


def test_el_repo_trae_el_marcador_y_sin_reemplazar_es_false() -> None:
    assert "'__CTA_FILTRO__'" in CONFIG.read_text(encoding="utf-8")
    assert _modo("'__CTA_FILTRO__'")["filtro"] is False


@pytest.mark.parametrize(
    ("literal", "esperado"),
    [
        ("'true'", True),
        ("'false'", False),
        ("''", False),
        ("'True'", False),
        ("'1'", False),
        ("'filtro'", False),
        ("undefined", False),
        ("true", False),
    ],
)
def test_solo_la_cadena_true_activa_el_filtro(literal: str, esperado: bool) -> None:
    resultado = _modo(literal)
    assert resultado["filtro"] is esperado
    assert resultado["atributos"] == {"data-cta-filtro": str(esperado).lower()}
