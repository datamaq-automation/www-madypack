// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/cantidad_en_pantalla.test.mjs
/* arranque.js: el total se actualiza al escribir la cantidad y el error aparece al salir del campo (#524). */
import test from "node:test";
import assert from "node:assert/strict";
import { iniciarCotizacion } from "../../../static/js/cotizacion/arranque.js";

/* Página mínima: solo lo que usa arranque.js para la cantidad. */
function pagina() {
  const nodo = (o = {}) => ({
    value: "", textContent: "", className: "", name: "", type: "", dataset: {}, atributos: {}, oyentes: {},
    validity: { valid: true },
    addEventListener(e, f) { this.oyentes[e] = f; },
    setAttribute(k, v) { this.atributos[k] = v; },
    removeAttribute(k) { delete this.atributos[k]; },
    getAttribute(k) { return this.atributos[k] ?? null; },
    appendChild() {}, querySelector: () => nodo(), querySelectorAll: () => [],
    ...o,
  });
  const cantidad = nodo({ id: "mp-l0-cantidad", name: "bolsas[0][cantidad]", type: "text" });
  const linea = nodo({ cloneNode: () => linea, querySelector: (s) => (s.includes("cantidad") ? cantidad : nodo()) });
  const ids = {
    config: nodo({ textContent: '{"max_bolsas":10,"cantidad_minima":1000}' }),
    "mp-order-list": nodo({ querySelector: () => linea, querySelectorAll: () => [linea] }),
  };
  const doc = {
    referrer: "", querySelector: () => nodo(), querySelectorAll: () => [], createElement: () => nodo(),
    getElementById: (id) => (ids[id] ??= nodo({ id })),
  };
  iniciarCotizacion(doc, { location: { pathname: "/", search: "", hostname: "sitio.test" } });
  const { oyentes } = ids["mp-order-list"];
  return {
    total: ids["mp-order-total"],
    error: () => doc.getElementById("mp-l0-cantidad-error").textContent,
    escribir(texto) { cantidad.value = texto; oyentes.input({ target: cantidad }); },
    salir: () => oyentes.focusout({ target: cantidad }),
  };
}

test("el total se actualiza al escribir la cantidad", () => {
  const p = pagina();
  p.escribir("1.500");
  assert.equal(p.total.textContent, "Total: 1.500 unidades");
  p.escribir("500");
  assert.match(p.total.textContent, /^Total: 500 unidades\. El pedido mínimo/);
  assert.match(p.total.className, /is-low/);
  p.escribir("1.5");
  assert.equal(p.total.textContent, "");
});

test("el error aparece al salir del campo y se va al corregirlo", () => {
  const p = pagina();
  p.salir();
  assert.equal(p.error(), "", "vacío no se marca al pasar de largo");
  p.escribir("1.5");
  assert.equal(p.error(), "", "no se marca mientras se escribe");
  p.salir();
  assert.equal(p.error(), "Ingresá un número entero.");
  p.escribir("1.500");
  assert.equal(p.error(), "");
});
