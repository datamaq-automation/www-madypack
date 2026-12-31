// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_envio.test.mjs
/* Un envío que falla en el chat no deja una promesa rechazada sin manejar, se avisa y se reporta. */
import test from "node:test";
import assert from "node:assert/strict";
import { montar } from "../../../static/js/asistente/asistente.js";

const AVISO = "No pudimos procesar tu consulta. Probá de nuevo en un momento.";
const vuelta = () => new Promise((r) => setTimeout(r, 0));

function nodo() {
  return {
    hijos: [], hidden: true, dataset: {}, oyentes: {}, value: "", textContent: "",
    appendChild(h) { this.hijos.push(h); },
    replaceChildren() { this.hijos = []; },
    remove() { this.quitado = true; },
    setAttribute() {}, focus() {}, querySelector: () => null,
    addEventListener(e, f) { this.oyentes[e] = f; },
  };
}

function chat(decir) {
  const [raiz, abrir, panel, lista, botones, form, campo] = Array.from({ length: 7 }, nodo);
  raiz.dataset.habilitado = "true";
  const partes = {
    ".mp-asistente__panel": panel, ".mp-asistente__mensajes": lista,
    ".mp-asistente__opciones": botones, form,
  };
  raiz.querySelector = (s) => partes[s] || null;
  form.querySelector = (s) => (s === "input" ? campo : null);
  const doc = {
    getElementById: (id) => (id === "mp-asistente" ? raiz : abrir),
    createElement: nodo, querySelectorAll: () => [],
  };
  const inicio = { error: false, texto: "Hola", opciones: ["Sin logo"], estado: "saludo" };
  montar(doc, { id: "x", iniciar: async () => inicio, decir, mensajesOperador: async () => ({ mensajes: [] }) });
  return { abrir, lista, botones, form, campo };
}

async function probar(t, disparar) {
  const rechazos = [];
  const anotar = (motivo) => rechazos.push(motivo);
  process.on("unhandledRejection", anotar);
  const reportes = [];
  t.mock.method(globalThis, "fetch", async (url, opciones) => {
    if (opciones && opciones.body) reportes.push(JSON.parse(opciones.body).tipo);
    return { ok: false, json: async () => ({}) };
  });
  t.mock.timers.enable({ apis: ["setInterval"] });
  try {
    const c = chat(async () => { throw new Error("falla"); });
    c.abrir.oyentes.click();
    await vuelta();
    disparar(c);
    await vuelta();
    await vuelta();
    assert.deepEqual(rechazos, []);
    assert.deepEqual(reportes.filter((r) => r === "envio_fallido"), ["envio_fallido"]);
    assert.equal(c.lista.hijos.at(-1).textContent, AVISO);
    assert.ok(c.campo.value, "lo que no se pudo enviar vuelve al campo");
    assert.ok(c.lista.hijos.at(-2).quitado, "al reenviar no se ve dos veces");
    /* No queda bloqueado: se puede mandar otro mensaje. */
    c.campo.value = "de nuevo";
    c.form.oyentes.submit({ preventDefault() {} });
    await vuelta();
    assert.equal(c.lista.hijos.at(-2).textContent, "de nuevo");
  } finally {
    process.off("unhandledRejection", anotar);
  }
}

test("mensaje escrito que falla", (t) => probar(t, ({ form, campo }) => {
  campo.value = "mil bolsas";
  form.oyentes.submit({ preventDefault() {} });
}));

test("opción tocada que falla", (t) => probar(t, ({ botones }) => {
  botones.hijos[0].oyentes.click();
}));

test("doble clic en una opción: se manda una sola vez", async (t) => {
  t.mock.method(globalThis, "fetch", async () => ({ ok: false, json: async () => ({}) }));
  t.mock.timers.enable({ apis: ["setInterval"] });
  const enviados = [];
  const c = chat(async (texto) => {
    enviados.push(texto);
    return { error: false, texto: "¿Medida?", opciones: [], estado: "pedido" };
  });
  c.abrir.oyentes.click();
  await vuelta();
  const opcion = c.botones.hijos[0];
  opcion.oyentes.click();
  opcion.oyentes.click();
  await vuelta();
  assert.deepEqual(enviados, ["Sin logo"]);
  assert.deepEqual(c.lista.hijos.map((h) => h.textContent), ["Hola", "Sin logo", "¿Medida?"]);
});
