// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_vista.test.mjs
/* Con el teclado abierto, la última respuesta del chat sigue a la vista. */
import test from "node:test";
import assert from "node:assert/strict";
import { montar } from "../../../static/js/asistente/asistente.js";

function emisor() {
  const oyentes = {};
  return {
    addEventListener(e, f) { oyentes[e] = f; },
    emitir(e) { oyentes[e]?.(); },
  };
}

/* Chat montado sobre una lista con medidas: 400 px de contenido y un último mensaje de 40. */
function chat(t) {
  const nodo = () => Object.assign(emisor(), {
    hidden: true, dataset: {}, value: "", textContent: "", style: {},
    appendChild() {}, replaceChildren() {}, setAttribute() {}, focus() {}, querySelector: () => null,
  });
  const [raiz, abrir, panel, botones, form, campo] = Array.from({ length: 6 }, nodo);
  let arriba = 0;
  const lista = Object.assign(nodo(), {
    offsetTop: 0, scrollHeight: 400, clientHeight: 300,
    lastElementChild: { offsetTop: 360, offsetHeight: 40 },
  });
  Object.defineProperty(lista, "scrollTop", {
    get: () => Math.min(arriba, lista.scrollHeight - lista.clientHeight),
    set: (v) => { arriba = v; arriba = lista.scrollTop; },
  });
  const partes = {
    ".mp-asistente__panel": panel, ".mp-asistente__mensajes": lista,
    ".mp-asistente__opciones": botones, form,
  };
  raiz.dataset.habilitado = "true";
  raiz.querySelector = (s) => partes[s] || null;
  form.querySelector = (s) => (s === "input" ? campo : null);

  let alCambiarDeAlto = () => {};
  const vista = Object.assign(emisor(), { height: 640, offsetTop: 0, scale: 1 });
  const previos = ["ResizeObserver", "visualViewport", "innerHeight"].map((k) => [k, globalThis[k]]);
  globalThis.ResizeObserver = class { constructor(f) { alCambiarDeAlto = f; } observe() {} };
  globalThis.visualViewport = vista;
  globalThis.innerHeight = 640;
  t.after(() => previos.forEach(([k, v]) => { globalThis[k] = v; }));

  const doc = {
    getElementById: (id) => (id === "mp-asistente" ? raiz : abrir),
    createElement: nodo, querySelectorAll: () => [],
  };
  montar(doc, { id: "x", iniciar: async () => ({}), decir: async () => ({}) });
  return {
    panel, lista, vista,
    achicar(alto) { lista.clientHeight = alto; alCambiarDeAlto(); },
  };
}

test("al achicarse el área de mensajes, se vuelve al último", (t) => {
  const c = chat(t);
  c.lista.scrollTop = 100;
  c.achicar(64);
  assert.equal(c.lista.scrollTop, 336);
  c.lista.emitir("scroll");       // el evento de ese movimiento llega tarde,
  c.achicar(50);                  // con el teclado todavía subiendo
  assert.equal(c.lista.scrollTop, 350);
});

test("quien subió a leer no es arrastrado al final", (t) => {
  const c = chat(t);
  c.achicar(300);
  c.lista.scrollTop = 20;
  c.lista.emitir("scroll");
  c.achicar(64);
  assert.equal(c.lista.scrollTop, 20);
});

test("quien bajó a leer el final de una respuesta larga sigue al final", (t) => {
  const c = chat(t);
  Object.assign(c.lista, { scrollHeight: 900, lastElementChild: { offsetTop: 200, offsetHeight: 700 } });
  c.lista.scrollTop = 600;          // bajó hasta el final
  c.lista.emitir("scroll");
  c.achicar(64);
  assert.equal(c.lista.scrollTop, 836);
});

test("quien bajó sin llegar al final no se mueve", (t) => {
  const c = chat(t);
  Object.assign(c.lista, { scrollHeight: 900, lastElementChild: { offsetTop: 200, offsetHeight: 700 } });
  c.lista.scrollTop = 400;
  c.lista.emitir("scroll");
  c.achicar(64);
  assert.equal(c.lista.scrollTop, 400);
});

test("teclado que tapa la página: el panel se ajusta a lo visible y después vuelve", (t) => {
  const c = chat(t);
  c.vista.height = 340;
  c.vista.emitir("resize");
  assert.deepEqual(c.panel.style, { top: "auto", bottom: "308px", height: "324px", zIndex: "61" });
  assert.equal(c.lista.style.minHeight, "64px");
  c.vista.height = 640;
  c.vista.emitir("resize");
  assert.deepEqual(c.panel.style, { top: "", bottom: "", height: "", zIndex: "" });
});

test("acercar con los dedos no se toma como teclado", (t) => {
  const c = chat(t);
  Object.assign(c.vista, { height: 320, scale: 2 });
  c.vista.emitir("resize");
  assert.equal(c.panel.style.height, "");
});
