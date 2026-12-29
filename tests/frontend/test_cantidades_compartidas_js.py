# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_cantidades_compartidas_js.py
"""El navegador lee la cantidad con la misma regla que el servidor (#526), con los mismos casos."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.domain.test_cotizacion import CANTIDADES_RECHAZADAS, CANTIDADES_VALIDAS

FORMULARIO = (
    Path(__file__).resolve().parents[2] / "static" / "js" / "cotizacion" / "formulario.js"
).as_uri()
DOMINIO = FORMULARIO.replace("formulario.js", "dominio.js")

NODE = shutil.which("node") or ""
pytestmark = pytest.mark.skipif(not NODE, reason="node no está instalado")

# Por cada texto: las unidades que lee el navegador y el error que muestra ('' si lo acepta).
SCRIPT = f"""
import {{ unidadesDe }} from '{DOMINIO}';
import {{ mensajeDeCampo }} from '{FORMULARIO}';
const leer = (value) => [
  unidadesDe(value),
  mensajeDeCampo({{ name: 'bolsas[0][cantidad]', value, validity: {{ valid: true }} }}),
];
console.log(JSON.stringify(JSON.parse(process.argv[1]).map(leer)));
"""


def _leer(textos: list[str]) -> list[tuple[int | None, str]]:
    salida = subprocess.run(
        [NODE, "--input-type=module", "-e", SCRIPT, json.dumps(textos)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return [(unidades, error) for unidades, error in json.loads(salida.stdout)]


def test_lo_que_acepta_el_servidor_vale_lo_mismo_en_el_navegador() -> None:
    leidas = _leer(list(CANTIDADES_VALIDAS))
    assert leidas == [(unidades, "") for unidades in CANTIDADES_VALIDAS.values()]


def test_lo_que_rechaza_el_servidor_tambien_lo_frena_el_navegador() -> None:
    aceptadas = [
        texto
        for texto, (_, error) in zip(
            CANTIDADES_RECHAZADAS, _leer(CANTIDADES_RECHAZADAS), strict=True
        )
        if not error
    ]
    assert aceptadas == []
