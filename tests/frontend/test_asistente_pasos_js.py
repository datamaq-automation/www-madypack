# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_pasos_js.py
"""Eventos del recorrido del chat a partir de los pasos que manda el servidor, con Node."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
MODULO = RAIZ_REPO / "static" / "js" / "medicion" / "whatsapp-madybot.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
const { eventosDePasos, motivoDelEnlace } = await import(process.argv[1]);
const emitidos = new Set();
const turnos = JSON.parse(process.argv[2]).map((pasos) => eventosDePasos(pasos, emitidos));
const motivo = motivoDelEnlace('https://api.whatsapp.com/send/?utm_source=madybot&utm_content=calificado');
console.log(JSON.stringify({ turnos, motivo }));
"""


def _correr(mensajes: list[str | None]) -> dict[str, Any]:
    salida = subprocess.run(
        [str(NODE), "--input-type=module", "-e", RUNNER, str(MODULO), json.dumps(mensajes)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return dict(json.loads(salida.stdout))


def test_cada_evento_sale_una_sola_vez_por_conversacion() -> None:
    turnos = _correr(["empezo,termino", "termino", "califico", "empezo", None])["turnos"]
    assert turnos == [["asistente_inicio", "lead_asistente"], [], ["asistente_califica"], [], []]


def test_los_pasos_sin_evento_o_desconocidos_no_emiten_nada() -> None:
    turnos = _correr(["no_califico_minimo,no_califico_medida", "toString", "otro"])["turnos"]
    assert turnos == [[], [], []]


def test_el_motivo_calificado_se_reconoce() -> None:
    assert _correr([])["motivo"] == "calificado"


TRANSPORTE = RAIZ_REPO / "static" / "js" / "asistente" / "transporte.js"
RUNNER_SONDEO = r"""
const { crearTransporte } = await import(process.argv[1]);
let tic;
globalThis.setInterval = (f) => { tic = f; return 1; };
globalThis.fetch = async () => ({ json: async () => ({ chatwoot_activo: true }) });
globalThis.WebSocket = undefined;
const recibidos = [];
const transporte = crearTransporte({
  conversacion: { id: 'x', mensajesOperador: async () => (
    { mensajes: [{ texto: 'Hola', pasos: 'empezo' }], siguiente: 1 }) },
  estaOculto: () => false,
  alMensaje: (texto, pasos) => recibidos.push([texto, pasos]),
  alAudioHabilitado: () => {},
});
await transporte.iniciar();
await tic();
console.log(JSON.stringify(recibidos));
"""


def test_el_sondeo_entrega_los_pasos_igual_que_el_websocket() -> None:
    salida = subprocess.run(
        [str(NODE), "--input-type=module", "-e", RUNNER_SONDEO, str(TRANSPORTE)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert json.loads(salida.stdout) == [["Hola", "empezo"]]
