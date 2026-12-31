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

/* Deja el primer envío en curso y aprieta Enter con un segundo mensaje en el campo. */
async function enterDuranteUnEnvio(t, { falla = false, despues = () => {} } = {}) {
  t.mock.method(globalThis, "fetch", async () => ({ ok: false, json: async () => ({}) }));
  t.mock.timers.enable({ apis: ["setInterval"] });
  const enviados = [];
  let responder;
  const c = chat((texto) => {
    enviados.push(texto);
    return new Promise((resolver, rechazar) => {
      responder = () => (falla ? rechazar(new Error("falla"))
        : resolver({ error: false, texto: "re " + texto, opciones: [], estado: "pedido" }));
    });
  });
  let frenado = 0;
  const enter = () => c.campo.oyentes.keydown?.({ key: "Enter", preventDefault() { frenado += 1; } });
  c.abrir.oyentes.click();
  await vuelta();
  c.campo.value = "primero";
  enter();
  c.form.oyentes.submit({ preventDefault() {} });
  await vuelta();
  c.campo.value = "segundo";
  enter();
  enter();
  despues(c);
  responder();
  await vuelta();
  await vuelta();
  return { ...c, enviados, frenado, responder: async () => { responder(); await vuelta(); } };
}

test("Enter durante un envío: el segundo sale una sola vez al terminar el primero", async (t) => {
  const c = await enterDuranteUnEnvio(t);
  assert.equal(c.frenado, 2, "sin envío en curso, Enter sigue su camino normal");
  assert.deepEqual(c.enviados, ["primero", "segundo"]);
  assert.equal(c.campo.value, "");
  await c.responder();
  assert.deepEqual(c.lista.hijos.map((h) => h.textContent),
    ["Hola", "primero", "re primero", "segundo", "re segundo"]);
});

test("si el texto en espera se cambia, no se manda solo", async (t) => {
  const c = await enterDuranteUnEnvio(t, { despues: ({ campo }) => { campo.value = "segundo y algo más"; } });
  assert.deepEqual(c.enviados, ["primero"]);
  assert.equal(c.campo.value, "segundo y algo más");
});

test("si el primero falla, el texto en espera queda en el campo", async (t) => {
  const c = await enterDuranteUnEnvio(t, { falla: true });
  assert.deepEqual(c.enviados, ["primero"]);
  assert.equal(c.campo.value, "segundo");
});
