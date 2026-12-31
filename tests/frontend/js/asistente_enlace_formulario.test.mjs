// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_enlace_formulario.test.mjs
/* El enlace al formulario que escribe el bot se toca: cierra el chat y baja a #cotizar (#598). */
import test from "node:test";
import assert from "node:assert/strict";
import { llenarBurbuja, partesConFormulario } from "../../../static/js/asistente/burbujas.js";

const URL_FORM = "https://sitio.test/#cotizar";

function nodo() {
  return {
    hijos: [], oyentes: {}, atributos: {}, pasos: [], textContent: "",
    appendChild(h) { this.hijos.push(h); },
    addEventListener(e, f) { this.oyentes[e] = f; },
    setAttribute(k, v) { this.atributos[k] = v; },
    focus() { this.pasos.push("foco"); },
    scrollIntoView() { this.pasos.push("a la vista"); },
  };
}

function burbuja(texto, formulario = nodo()) {
  const doc = { createElement: nodo, createTextNode: (v) => ({ textContent: v }), getElementById: () => formulario };
  const p = nodo();
  let cierres = 0;
  llenarBurbuja(doc, p, texto, { enlaceWhatsapp: nodo, cerrarChat: () => { cierres += 1; }, host: "sitio.test" });
  return { p, formulario, cierres: () => cierres };
}

test("solo es enlace la dirección de este sitio", () => {
  const tipos = (t) => partesConFormulario(t, "sitio.test").map((x) => x.tipo);
  assert.deepEqual(tipos(`Completalo acá:\n${URL_FORM}`), ["texto", "formulario"]);
  assert.deepEqual(tipos("https://otro.test/#cotizar"), ["texto"]);
  assert.deepEqual(tipos("https://sitio.test/#cotizar-otra"), ["texto"]);
  assert.deepEqual(tipos("https://[/#cotizar"), ["texto"]);
  assert.deepEqual(tipos("https://a%/#cotizar"), ["texto"]);
});

test("tocarlo cierra el chat y deja el formulario a la vista, sin pestaña nueva", () => {
  const c = burbuja(`Completalo acá:\n${URL_FORM}`);
  const enlace = c.p.hijos[1];
  assert.equal(enlace.textContent, "Cotizá tu pedido");
  assert.equal(enlace.target, undefined);
  let frenado = false;
  enlace.oyentes.click({ preventDefault: () => { frenado = true; } });
  assert.ok(frenado);
  assert.equal(c.cierres(), 1);
  assert.deepEqual(c.formulario.pasos, ["foco", "a la vista"]);
});

test("sin formulario en la página el enlace navega; un texto sin enlaces queda igual", () => {
  const c = burbuja(URL_FORM, null);
  c.p.hijos[0].oyentes.click({ preventDefault: () => assert.fail("tiene que navegar") });
  assert.equal(c.cierres(), 0);
  assert.equal(burbuja("Hola").p.textContent, "Hola");
});
