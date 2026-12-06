"""Modo del CTA (#474, #475): formulario-config.js es el único punto de lectura y lo normaliza.

Se ejecuta el archivo real del repo con Node (vm), con un `document` mínimo; sin navegador.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
CONFIG = RAIZ_REPO / "frontend" / "assets" / "js" / "formulario-config.js"
NODE = shutil.which("node")

RUNNER = r"""
const vm = require('node:vm');
const fs = require('node:fs');
const marca = "'__CTA_MODO__'";
const fuente = fs.readFileSync(process.argv[1], 'utf8').replace(marca, process.argv[2]);
const atributos = {};
const raiz = { setAttribute: (k, v) => { atributos[k] = v; } };
const contexto = { document: { documentElement: raiz } };
contexto.window = contexto;
vm.createContext(contexto);
vm.runInContext(fuente, contexto);
process.stdout.write(JSON.stringify({ modo: contexto.MP_CTA_MODO, atributos }));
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


def test_el_repo_trae_el_marcador_y_sin_reemplazar_es_original() -> None:
    assert "'__CTA_MODO__'" in CONFIG.read_text(encoding="utf-8")
    assert _modo("'__CTA_MODO__'")["modo"] == "original"


@pytest.mark.parametrize(
    ("literal", "esperado"),
    [
        ("'filtro'", "filtro"),
        ("'original'", "original"),
        ("''", "original"),
        ("'Filtro'", "original"),
        ("'otra-cosa'", "original"),
        ("undefined", "original"),
        ("true", "original"),
    ],
)
def test_solo_filtro_activa_el_modo_filtro(literal: str, esperado: str) -> None:
    resultado = _modo(literal)
    assert resultado["modo"] == esperado
    assert resultado["atributos"] == {"data-cta-modo": esperado}
