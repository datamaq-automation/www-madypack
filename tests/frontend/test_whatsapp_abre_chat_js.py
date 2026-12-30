# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_whatsapp_abre_chat_js.py
"""Un botón de WhatsApp que abre el chat no cuenta como clic a WhatsApp.

Ejecuta medicion.js y asistente.js juntos con un DOM falso: el clic pasa primero por los oyentes del
botón y después por los del documento, como en el navegador.
"""

# El JS de prueba va embebido como texto: sus líneas pueden superar 100 caracteres.
# ruff: noqa: E501

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "static" / "js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

PRUEBA = r"""
const chat = process.argv[2];
const oyentesDoc = [];
function nodo() {
  const n = { hidden: false, offsetHeight: 0, dataset: {}, style: { setProperty() {} }, oyentes: {},
    value: '', textContent: '', className: '' };
  Object.assign(n, { classList: { toggle() {}, add() {}, remove() {}, contains: () => false }, focus() {}, appendChild() {},
    replaceChildren() {}, setAttribute() {}, removeAttribute() {}, closest: () => null,
    querySelector: () => nodo(), addEventListener(e, f) { n.oyentes[e] = f; } });
  return n;
}
const boton = nodo();
boton.closest = (s) => (s === '.js-whatsapp' ? boton : null);
const raiz = nodo();
raiz.dataset.habilitado = chat === 'apagado' ? 'false' : 'true';
const panel = nodo();
panel.hidden = true;
const abrir = nodo();
let aperturas = 0;
abrir.click = () => { aperturas += 1; };
const form = nodo();
raiz.querySelector = (s) => (s === '.mp-asistente__panel' ? panel : s === 'form' ? form : nodo());
const porId = { 'mp-asistente': raiz, 'mp-asistente-abrir': abrir };
globalThis.window = globalThis;
globalThis.location = { hostname: 'madypack.com.ar', search: '' };
globalThis.localStorage = { getItem: () => 'si', setItem() {} };
globalThis.addEventListener = () => {};
globalThis.MP_MEDICION = { gtm: 'GTM-TEST01', dominios: ['madypack.com.ar'] };
globalThis.dataLayer = [];
globalThis.document = {
  head: nodo(), body: nodo(), documentElement: nodo(), createElement: nodo,
  getElementById: (id) => porId[id] ?? nodo(), querySelector: () => nodo(),
  querySelectorAll: (s) => (s === '.js-whatsapp' ? [boton] : []),
  addEventListener: (e, f) => { if (e === 'click') oyentesDoc.push(f); },
  getElementsByTagName: () => [{ parentNode: { insertBefore() {} } }],
};
await import('./medicion/medicion.js');
/* «sin_cargar»: el script del chat no llegó a ejecutarse. */
if (chat !== 'sin_cargar') await import('./asistente/asistente.js');
const evento = { target: boton, defaultPrevented: false,
  preventDefault() { this.defaultPrevented = true; } };
boton.oyentes.click?.(evento);
for (const f of oyentesDoc) f(evento);
console.log(JSON.stringify({ aperturas, navega: !evento.defaultPrevented,
  clics: globalThis.dataLayer.filter((e) => e.event === 'click_whatsapp').length }));
process.exit(0);
"""


@pytest.mark.parametrize(
    ("chat", "aperturas", "navega", "clics"),
    [("encendido", 1, False, 0), ("apagado", 0, True, 1), ("sin_cargar", 0, True, 1)],
)
def test_solo_cuenta_el_clic_que_lleva_a_whatsapp(
    tmp_path: Path, chat: str, aperturas: int, navega: bool, clics: int
) -> None:
    for carpeta in ("asistente", "medicion", "cotizacion"):
        shutil.copytree(JS / carpeta, tmp_path / carpeta)
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "prueba.mjs").write_text(PRUEBA, encoding="utf-8")
    assert NODE is not None
    salida = subprocess.run(
        [NODE, "prueba.mjs", chat],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert salida.returncode == 0, salida.stderr
    assert json.loads(salida.stdout.strip().splitlines()[-1]) == {
        "aperturas": aperturas,
        "navega": navega,
        "clics": clics,
    }
