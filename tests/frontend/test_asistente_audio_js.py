# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_audio_js.py
"""Pruebas JS/DOM del botón de audio en el widget del asistente (#325)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
ASISTENTE_JS = RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
import { codificarWavPcm16 } from './audio.js';
import { crearConversacion, montar } from './asistente.js';

const audioHabilitado = process.argv[2] === 'true';
globalThis.location = { protocol: 'https:', host: 'madypack.com.ar' };
globalThis.fetch = async () => ({
  json: async () => ({ audio_habilitado: audioHabilitado }),
});
globalThis.setInterval = () => ({ unref() {} });
Object.defineProperty(globalThis, 'navigator', {
  value: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [] }) } },
  configurable: true,
});
globalThis.AudioContext = class FakeCtx {};

function nodo() {
  const evs = {};
  return {
    hidden: true, className: '', textContent: '', value: '', children: [], dataset: {},
    setAttribute() {}, focus() {},
    addEventListener(e, f) { (evs[e] ||= []).push(f); },
    click() { (evs.click || []).forEach((f) => f({ preventDefault() {} })); },
    appendChild(c) { this.children.push(c); },
    replaceChildren() { this.children = []; },
    querySelector() { return null; },
  };
}

const abrir = nodo();
const panel = nodo();
const mensajes = nodo();
const opciones = nodo();
const campo = nodo();
const audioInput = nodo();
const audioBtn = nodo();
const micBtn = nodo();
const form = nodo();
form.querySelector = (s) => ({
  '.mp-asistente__audio-input': audioInput,
  '.mp-asistente__audio-btn': audioBtn,
  '.mp-asistente__mic-btn': micBtn,
}[s] || campo);
const verificacion = nodo();
const raiz = {
  dataset: { habilitado: 'true' },
  querySelector: (s) => ({
    '.mp-asistente__panel': panel,
    '.mp-asistente__mensajes': mensajes,
    '.mp-asistente__opciones': opciones,
    form,
    '.mp-asistente__verificacion': verificacion,
  }[s] || null),
};
const doc = {
  getElementById: (id) => ({ 'mp-asistente': raiz, 'mp-asistente-abrir': abrir }[id] || null),
  querySelectorAll: () => [],
  createElement: () => nodo(),
};

const pedidos = [];
const conv = crearConversacion(async (url, cuerpo, metodo) => {
  pedidos.push({ url, metodo: metodo || 'POST' });
  return {
    ok: true, id: 's-1', estado: 'saludo',
    respuesta: { clave: 'bienvenida', opciones: [], texto: 'Hola' },
  };
});
montar(doc, conv);
abrir.click();
for (let i = 0; i < 10; i++) await Promise.resolve();
await conv.enviarAudio(new Uint8Array([1, 2, 3]));
const wav = codificarWavPcm16(new Float32Array([0, 0.5, -0.5]), 16000);
const cabecera = String.fromCharCode(...wav.slice(0, 4), ...wav.slice(8, 12));
console.log(JSON.stringify({
  audioHidden: audioBtn.hidden,
  micHidden: micBtn.hidden,
  cabecera,
  wavLen: wav.length,
  pedidos,
}));
"""


@pytest.mark.parametrize(("habilitado", "esperado_oculto"), [(False, True), (True, False)])
def test_boton_audio_respeta_configuracion(habilitado: bool, esperado_oculto: bool) -> None:
    assert NODE is not None
    proc = subprocess.run(
        [NODE, "--input-type=module", "-", str(habilitado).lower()],
        input=RUNNER,
        cwd=ASISTENTE_JS.parent,
        text=True,
        capture_output=True,
        check=True,
    )
    salida = json.loads(proc.stdout.strip())
    assert salida["audioHidden"] is esperado_oculto
    assert salida["micHidden"] is esperado_oculto
    assert salida["cabecera"] == "RIFFWAVE"
    assert salida["wavLen"] == 44 + 6
    assert salida["pedidos"][-1] == {
        "url": "/api/asistente/conversaciones/s-1/audio",
        "metodo": "POST_AUDIO",
    }


def test_static_js_no_usa_inner_html() -> None:
    for archivo in (RAIZ_REPO / "static" / "js").rglob("*.js"):
        assert "innerHTML" not in archivo.read_text(encoding="utf-8"), str(archivo)
