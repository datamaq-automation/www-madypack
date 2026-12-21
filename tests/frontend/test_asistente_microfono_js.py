# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_microfono_js.py
# ruff: noqa: E501 (el JS embebido tiene líneas largas)
"""Micrófono estilo WhatsApp del chat (#350, tarea 4), probado con Node y un DOM simulado.

Mantener apretado para grabar y soltar para enviar. Soltar fuera del botón cancela.
Por teclado (clic con detail 0) alterna: empieza y después envía. Los clics de puntero
no disparan la alternancia.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
ASISTENTE_JS = RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
import { montar, crearConversacion } from './asistente.js';

const escenario = process.argv[2];
globalThis.location = { protocol: 'https:', host: 'madypack.com.ar' };
globalThis.fetch = async () => ({ json: async () => ({ audio_habilitado: true }) });
globalThis.setInterval = () => 1;
globalThis.clearInterval = () => {};
Object.defineProperty(globalThis, 'navigator', {
  value: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) } },
  configurable: true,
});
class FakeCtx {
  constructor() { this.sampleRate = 16000; this.destination = {}; }
  createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
  createScriptProcessor() { return { connect() {}, disconnect() {}, onaudioprocess: null }; }
  createGain() { return { gain: { value: 0 }, connect() {}, disconnect() {} }; }
  async close() {}
}
globalThis.AudioContext = FakeCtx;
globalThis.URL.createObjectURL = () => 'blob:x';

function nodo() {
  const evs = {};
  return {
    hidden: true, className: '', textContent: '', value: '', children: [], dataset: {}, atributos: {},
    setAttribute(k, v) { this.atributos[k] = v; }, focus() {},
    addEventListener(e, f) { (evs[e] ||= []).push(f); },
    dispatch(e, datos) { (evs[e] || []).forEach((f) => f({ preventDefault() {}, ...datos })); },
    click(datos) { this.dispatch('click', datos); },
    appendChild(c) { this.children.push(c); },
    replaceChildren() { this.children = []; },
    querySelector() { return null; },
    getBoundingClientRect() { return { left: 0, right: 100, top: 0, bottom: 50 }; },
    setPointerCapture() {},
  };
}
const abrir = nodo(); const panel = nodo(); const mensajes = nodo(); const opciones = nodo();
const campo = nodo(); const audioInput = nodo(); const audioBtn = nodo(); const micBtn = nodo(); const form = nodo();
form.querySelector = (s) => ({ '.mp-asistente__audio-input': audioInput, '.mp-asistente__audio-btn': audioBtn,
  '.mp-asistente__mic-btn': micBtn }[s] || campo);
const verificacion = nodo();
const raiz = { dataset: { habilitado: 'true' }, querySelector: (s) => ({ '.mp-asistente__panel': panel,
  '.mp-asistente__mensajes': mensajes, '.mp-asistente__opciones': opciones, form,
  '.mp-asistente__verificacion': verificacion }[s] || null) };
const doc = { getElementById: (id) => ({ 'mp-asistente': raiz, 'mp-asistente-abrir': abrir }[id] || null),
  querySelectorAll: () => [], createElement: () => nodo() };

const pedidos = [];
const conv = crearConversacion(async (url, cuerpo, metodo) => {
  pedidos.push({ url, metodo: metodo || 'POST' });
  return { ok: true, id: 's-1', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], texto: 'Hola' } };
});
montar(doc, conv);
abrir.click();
for (let i = 0; i < 10; i++) await Promise.resolve();
micBtn.hidden = false;

const esperar = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
const audios = () => pedidos.filter((p) => p.metodo === 'POST_AUDIO').length;
const registro = {};
if (escenario === 'soltar_dentro') {
  micBtn.dispatch('pointerdown', { button: 0, pointerId: 1 });
  await esperar();
  registro.grabandoTrasApretar = micBtn.atributos['aria-pressed'];
  micBtn.dispatch('pointerup', { clientX: 10, clientY: 10 });
} else if (escenario === 'soltar_fuera') {
  micBtn.dispatch('pointerdown', { button: 0, pointerId: 1 });
  await esperar();
  micBtn.dispatch('pointerup', { clientX: 500, clientY: 500 });
} else if (escenario === 'teclado') {
  micBtn.click({ detail: 0 });
  await esperar();
  registro.trasPrimerEnter = micBtn.atributos['aria-pressed'];
  micBtn.click({ detail: 0 });
} else if (escenario === 'clic_de_puntero') {
  micBtn.click({ detail: 1 });
}
await esperar();
await esperar();
registro.audios = audios();
registro.pressedFinal = micBtn.atributos['aria-pressed'];
console.log(JSON.stringify(registro));
"""


def _correr(escenario: str) -> dict[str, Any]:
    assert NODE is not None
    proc = subprocess.run(
        [NODE, "--input-type=module", "-", escenario],
        input=RUNNER,
        cwd=ASISTENTE_JS.parent,
        text=True,
        capture_output=True,
        check=True,
    )
    salida: dict[str, Any] = json.loads(proc.stdout.strip().splitlines()[-1])
    return salida


def test_soltar_dentro_del_boton_envia_el_audio() -> None:
    salida = _correr("soltar_dentro")
    assert salida["grabandoTrasApretar"] == "true"
    assert salida["audios"] == 1
    assert salida["pressedFinal"] == "false"


def test_soltar_fuera_del_boton_cancela_sin_enviar() -> None:
    salida = _correr("soltar_fuera")
    assert salida["audios"] == 0
    assert salida["pressedFinal"] == "false"


def test_teclado_alterna_empieza_y_envia() -> None:
    salida = _correr("teclado")
    assert salida["trasPrimerEnter"] == "true"
    assert salida["audios"] == 1


def test_el_clic_de_puntero_no_alterna_la_grabacion() -> None:
    salida = _correr("clic_de_puntero")
    assert salida["audios"] == 0
