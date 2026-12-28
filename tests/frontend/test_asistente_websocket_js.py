# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_websocket_js.py
"""Transporte del widget en JS: WebSocket con fallback a polling (#259)."""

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
import { montar } from './asistente.js';

const sinWebSocket = process.argv[2] === 'true';
const chatwootActivo = process.argv[3] !== 'false';
const intervalos = [];
const sockets = [];
globalThis.location = { protocol: 'https:', host: 'madypack.com.ar' };
globalThis.fetch = async () => ({
  json: async () => ({ chatwoot_activo: chatwootActivo }),
});
globalThis.setInterval = (fn, ms) => {
  const t = { fn, ms, unref() {} };
  intervalos.push(t);
  return t;
};
globalThis.WebSocket = sinWebSocket ? undefined : class FakeWs {
  constructor(url) {
    this.url = url;
    sockets.push(this);
  }
  close() {
    if (this.onclose) this.onclose();
  }
};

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
const form = nodo();
form.querySelector = () => nodo();
const verificacion = nodo();
const raiz = {
  dataset: { habilitado: 'true' },
  querySelector: (s) => ({
    '.mp-asistente__panel': panel,
    '.mp-asistente__mensajes': mensajes,
    '.mp-asistente__opciones': opciones,
    form,
    '.mp-asistente__verificacion': verificacion,
  })[s] || null,
};
const doc = {
  getElementById: (id) => ({ 'mp-asistente': raiz, 'mp-asistente-abrir': abrir })[id] || null,
  createElement: () => nodo(),
  querySelectorAll: () => [],
};

const conv = {
  id: 'ses-1',
  iniciar: async () => ({ error: false, texto: 'Hola', opciones: [] }),
  decir: async () => ({ error: false, texto: '', opciones: [] }),
  mensajesOperador: async () => ({ mensajes: [], siguiente: 0 }),
};

montar(doc, conv);
abrir.click();
await new Promise((r) => setTimeout(r, 20));

const wsUrls = sockets.map((s) => s.url);
const intervalosAntesClose = intervalos.length;
if (sockets[0]) {
  sockets[0].onmessage({ data: JSON.stringify({ id: '1', texto: 'Asesor WS' }) });
  sockets[0].close();
}

process.stdout.write(JSON.stringify({
  wsUrls,
  intervalosAntesClose,
  intervalosTrasClose: intervalos.length,
  burbujas: mensajes.children.map((c) => c.textContent),
}));
"""


def _correr(tmp_path: Path, sin_websocket: bool) -> dict[str, Any]:
    shutil.copytree(RAIZ_REPO / "static" / "js", tmp_path / "js", dirs_exist_ok=True)
    (tmp_path / "js" / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    carpeta = tmp_path / "js" / "asistente"
    runner = carpeta / "runner.mjs"
    runner.write_text(RUNNER, encoding="utf-8")
    proc = subprocess.run(
        [NODE or "node", str(runner), "true" if sin_websocket else "false"],
        cwd=carpeta,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    resultado: dict[str, Any] = json.loads(proc.stdout)
    return resultado


def test_con_websocket_disponible_conecta_ws_y_cae_a_polling_al_cerrar(tmp_path: Path) -> None:
    res = _correr(tmp_path, False)
    assert res["wsUrls"] == ["wss://madypack.com.ar/api/asistente/conversaciones/ses-1/ws?desde=0"]
    assert res["intervalosAntesClose"] == 0
    assert res["intervalosTrasClose"] == 1
    assert res["burbujas"] == ["Hola", "Asesor WS"]


def test_sin_websocket_en_el_navegador_usa_polling_directo(tmp_path: Path) -> None:
    res = _correr(tmp_path, True)
    assert res["wsUrls"] == []
    assert res["intervalosAntesClose"] == 1
    assert res["burbujas"] == ["Hola"]
