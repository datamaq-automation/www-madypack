// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_foco.test.mjs
/* Foco y desplazamiento del chat (#350): el foco no cae en <body> y la última pregunta queda a la vista. */
import test from "node:test";
import assert from "node:assert/strict";
import { montar } from "../../../static/js/asistente/asistente.js";
import { crearConversacion } from "../../../static/js/asistente/cliente.js";
import { renderizarFormularioContacto } from "../../../static/js/asistente/contacto.js";

const vuelta = () => new Promise((r) => setTimeout(r, 0));

/* DOM mínimo: como en el navegador, quitar o deshabilitar el control con foco lo manda a <body>. */
function documento() {
  const doc = { body: {}, querySelectorAll: () => [] };
  doc.activeElement = doc.body;
  const soltar = (n) => { if (doc.activeElement === n) doc.activeElement = doc.body; };
  doc.createElement = () => {
    const n = {
      hijos: [], hidden: false, dataset: {}, atributos: {}, oyentes: {}, value: "", textContent: "",
      get disabled() { return this.inactivo; },
      set disabled(v) { this.inactivo = v; if (v) soltar(this); },
      get lastElementChild() { return this.hijos.at(-1); },
      appendChild(h) { this.hijos.push(h); },
      replaceChildren() { this.hijos.forEach(soltar); this.hijos = []; },
      contains(x) { return this === x || this.hijos.includes(x); },
      setAttribute(k, v) { this.atributos[k] = v; },
      addEventListener(e, f) { this.oyentes[e] = f; },
      querySelector: () => null,
      focus() { if (!this.inactivo) doc.activeElement = this; },
    };
    return n;
  };
  return doc;
}

async function chat(t) {
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({}) }));
  const doc = documento();
  const [raiz, abrir, panel, lista, botones, form, campo] = Array.from({ length: 7 }, doc.createElement);
  raiz.dataset.habilitado = "true";
  panel.hidden = true;
  const partes = {
    ".mp-asistente__panel": panel, ".mp-asistente__mensajes": lista,
    ".mp-asistente__opciones": botones, form,
  };
  raiz.querySelector = (s) => partes[s] || null;
  form.querySelector = (s) => (s === "input" ? campo : null);
  doc.getElementById = (id) => (id === "mp-asistente" ? raiz : abrir);
  /* El área de mensajes se achica cuando hay opciones: el alto desplazable cambia después de la burbuja. */
  Object.defineProperty(lista, "scrollHeight", { get: () => (botones.hijos.length ? 900 : 500) });
  lista.scrollTop = 0;
  const pregunta = { error: false, texto: "¿Medida?", opciones: ["A", "B"], estado: "pedido" };
  montar(doc, { id: "x", iniciar: async () => ({ ...pregunta, opciones: [] }), decir: async () => pregunta });
  abrir.oyentes.click();
  await vuelta();
  const escribir = async () => {
    campo.value = "2000 bolsas";
    form.oyentes.submit({ preventDefault() {} });
    await vuelta();
  };
  return { doc, lista, botones, campo, panel, escribir };
}

test("quien escribe conserva el foco en el campo", async (t) => {
  const c = await chat(t);
  await c.escribir();
  assert.equal(c.doc.activeElement, c.campo);
});

test("quien elige una opción va a los mensajes", async (t) => {
  const c = await chat(t);
  await c.escribir();
  c.botones.hijos[0].focus();
  c.botones.hijos[0].oyentes.click();
  await vuelta();
  assert.equal(c.doc.activeElement, c.lista);
});

test("no le saca el foco a otra parte de la página", async (t) => {
  const c = await chat(t);
  const otro = c.doc.createElement();
  c.campo.value = "hola";
  const envio = c.escribir();
  otro.focus();
  await envio;
  assert.equal(c.doc.activeElement, otro);
});

test("la pregunta queda a la vista después de dibujar las opciones", async (t) => {
  const c = await chat(t);
  await c.escribir();
  assert.equal(c.lista.scrollTop, 900);
});

test("contacto rechazado: marca el campo y le da el foco", async () => {
  const doc = documento();
  const caja = doc.createElement();
  const form = renderizarFormularioContacto(doc, caja, async () => ({ error: true, errores: ["email"] }));
  const campo = (nombre) => form.hijos.find((h) => h.name === nombre);
  for (const nombre of ["nombre", "email", "celular"]) campo(nombre).value = "x";
  await form.oyentes.submit({ preventDefault() {} });
  assert.equal(campo("email").atributos["aria-invalid"], "true");
  assert.equal(campo("nombre").atributos["aria-invalid"], "false");
  assert.equal(doc.activeElement, campo("email"));
});

test("los dos formatos de rechazo del servidor informan el campo", async () => {
  const inicio = { ok: true, id: "x", estado: "contacto", respuesta: {} };
  for (const rechazo of [{ ok: false, errores: ["celular"] }, { detail: [{ loc: ["body", "celular"] }] }]) {
    const respuestas = [inicio, rechazo];
    const c = crearConversacion(async () => respuestas.shift());
    await c.iniciar("");
    assert.deepEqual((await c.enviarContacto({ celular: "abc" })).errores, ["celular"]);
  }
});
