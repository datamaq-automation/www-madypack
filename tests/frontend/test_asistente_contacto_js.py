# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_contacto_js.py
"""Tests JS/DOM del mini-formulario de contacto de MadyBot (#340, Opción A)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
ASISTENTE_DIR = RAIZ_REPO / "static" / "js" / "asistente"
CONTACTO_JS = ASISTENTE_DIR / "contacto.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
import { crearConversacion } from './cliente.js';
import { atribucionDesdeUrl } from './contacto.js';
import { montar } from './asistente.js';

function el(tag) {
  const nodo = {
    tagName: tag.toUpperCase(),
    className: '',
    children: [],
    dataset: {},
    attributes: {},
    hidden: false,
    disabled: false,
    value: '',
    textContent: '',
    listeners: {},
    appendChild(h) { this.children.push(h); return h; },
    replaceChildren(...items) { this.children = [...items]; },
    addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    querySelector(sel) {
      const m = sel.match(/^\.(.+)$/);
      const buscado = m ? m[1] : null;
      const cola = [...this.children];
      while (cola.length) {
        const cur = cola.shift();
        const clases = String(cur.className || '').split(/\s+/);
        if ((buscado && clases.includes(buscado)) || cur.tagName.toLowerCase() === sel) return cur;
        cola.push(...(cur.children || []));
      }
      return null;
    },
    querySelectorAll() { return []; },
    focus() {},
    async dispatch(ev, extra = {}) {
      for (const fn of this.listeners[ev] || []) {
        await fn({ preventDefault() {}, ...extra });
      }
    },
  };
  return nodo;
}

const llamadas = [];
const conv = crearConversacion(async (url, body) => {
  llamadas.push({ url, body });
  if (url.endsWith('/conversaciones')) {
    return { ok: true, id: 's1', estado: 'saludo', respuesta: { texto: 'Hola', opciones: [] } };
  }
  if (body && body.email === 'malo') return { ok: false, errores: ['email'] };
  return {
    ok: true,
    id: 's1',
    estado: 'cierre',
    respuesta: { texto: 'Estimado $1000', opciones: [] },
  };
});

await conv.iniciar('');
const errRes = await conv.enviarContacto({ nombre: 'Ana', email: 'malo', celular: '1155550000' });
const okRes = await conv.enviarContacto({
  nombre: 'Ana',
  email: 'ana@ejemplo.test',
  celular: '1155550000',
});
const attr = atribucionDesdeUrl({ search: '?utm_source=google&utm_medium=cpc&nada=1' });

const panel = el('div'); panel.className = 'mp-asistente__panel'; panel.hidden = true;
const mensajes = el('div'); mensajes.className = 'mp-asistente__mensajes';
const opciones = el('div'); opciones.className = 'mp-asistente__opciones';
const form = el('form');
const input = el('input');
form.appendChild(input);
panel.appendChild(mensajes);
panel.appendChild(opciones);
panel.appendChild(form);
const abrir = el('button'); abrir.hidden = true;
const raiz = el('div'); raiz.dataset = { habilitado: 'true' };
raiz.appendChild(panel);
const doc = {
  getElementById(id) {
    if (id === 'mp-asistente') return raiz;
    return id === 'mp-asistente-abrir' ? abrir : null;
  },
  createElement(tag) { return el(tag); },
  querySelectorAll() { return []; },
};

globalThis.location = { search: '?utm_source=meta', protocol: 'https:', host: 'madypack.com.ar' };
globalThis.fetch = async () => ({
  json: async () => ({ chatwoot_activo: false }),
});

const enviadosContacto = [];
const mockConv = {
  id: 's2',
  async iniciar() {
    return { error: false, texto: 'Pasame tus datos', opciones: [], estado: 'contacto' };
  },
  async decir() { return { error: false, texto: 'ok', opciones: [], estado: 'saludo' }; },
  async enviarContacto(datos) {
    enviadosContacto.push(datos);
    return { error: false, texto: 'Tu estimado es $300.000', opciones: [], estado: 'cierre' };
  },
};

montar(doc, mockConv);
await abrir.dispatch('click');
await new Promise((r) => setTimeout(r, 20));
const miniForm = opciones.children[0];
const inputs = miniForm.children.filter((c) => c.tagName === 'INPUT');
inputs[0].value = 'Ana Pérez';
inputs[1].value = 'ana@ejemplo.test';
inputs[2].value = '1155550000';
inputs[3].value = 'Panadería';
await miniForm.dispatch('submit');
await new Promise((r) => setTimeout(r, 20));

console.log(JSON.stringify({
  llamadas,
  errRes,
  okRes,
  attr,
  miniFormClass: miniForm.className,
  enviadosContacto,
  burbujas: mensajes.children.map((b) => b.textContent),
}));
"""


def _ejecutar() -> dict[str, Any]:
    assert NODE is not None
    proc = subprocess.run(
        [NODE, "--input-type=module", "-e", RUNNER],
        cwd=ASISTENTE_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    resultado: dict[str, Any] = json.loads(proc.stdout)
    return resultado


def test_cliente_enviar_contacto_y_atribucion() -> None:
    res = _ejecutar()
    assert res["errRes"]["error"] is True
    assert res["errRes"]["errores"] == ["email"]
    assert res["okRes"]["estado"] == "cierre"
    assert res["llamadas"][-1]["url"] == "/api/asistente/conversaciones/s1/contacto"
    assert res["attr"] == {"utm_source": "google", "utm_medium": "cpc"}


def test_dom_renderiza_miniformulario_en_estado_contacto_y_envia_lead() -> None:
    res = _ejecutar()
    assert res["miniFormClass"] == "mp-asistente__contacto"
    assert res["enviadosContacto"] == [
        {
            "utm_source": "meta",
            "nombre": "Ana Pérez",
            "email": "ana@ejemplo.test",
            "celular": "1155550000",
            "empresa": "Panadería",
        }
    ]
    assert res["burbujas"] == ["Pasame tus datos", "Tu estimado es $300.000"]


def test_contacto_js_nunca_usa_innerhtml() -> None:
    assert "innerHTML" not in CONTACTO_JS.read_text(encoding="utf-8")
