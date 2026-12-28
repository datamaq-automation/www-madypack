// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_verificacion.test.mjs
/* Turnstile puede cargar después de abrir el chat, o no cargar: se espera, se avisa y se reintenta (#507). */
import test from "node:test";
import assert from "node:assert/strict";
import { montar } from "../../../static/js/asistente/asistente.js";
import { crearVerificacion } from "../../../static/js/asistente/verificacion.js";

const vuelta = () => new Promise((r) => setTimeout(r, 0));
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

function preparar(t, { turnstile } = {}) {
  globalThis.MP_FORMULARIO = { turnstileSitekey: "1x00000000000000000000AA" };
  globalThis.turnstile = turnstile;
  t.after(() => { delete globalThis.MP_FORMULARIO; delete globalThis.turnstile; });
  const scripts = [];
  const doc = { createElement: () => ({}), head: { appendChild: (s) => scripts.push(s) } };
  const caja = { hidden: true };
  return { scripts, caja, pedirToken: crearVerificacion({ doc, caja, esperaMs: 40, cadaMs: 5 }) };
}

/* Widget de prueba: entrega un token distinto en cada pedido, salvo que `falla` diga lo contrario. */
function widget({ falla = false } = {}) {
  let opciones;
  let n = 0;
  const w = { falla, dibujos: 0, resets: 0 };
  const responder = () => setTimeout(() => (w.falla ? opciones["error-callback"]() : opciones.callback(`t${++n}`)), 0);
  w.render = (_, o) => { opciones = o; w.dibujos += 1; responder(); return "w0"; };
  w.reset = () => { w.resets += 1; responder(); };
  return w;
}

test("si Turnstile carga tarde, espera y entrega el token", async (t) => {
  const { pedirToken, caja } = preparar(t);
  setTimeout(() => { globalThis.turnstile = widget(); }, 15);
  assert.equal(await pedirToken(), "t1");
  assert.equal(caja.hidden, true);
});

test("si no carga dentro del tope, falla; el reintento pide el script otra vez y conecta", async (t) => {
  const { pedirToken, scripts } = preparar(t);
  await assert.rejects(pedirToken());
  assert.equal(scripts.length, 0);
  const segundo = pedirToken();
  assert.match(scripts[0].src, /^https:\/\/challenges\.cloudflare\.com\/turnstile\//);
  globalThis.turnstile = widget();
  assert.equal(await segundo, "t1");
});

test("un error del widget avisa después del tope y el reintento usa un token nuevo", async (t) => {
  const w = widget({ falla: true });
  const { pedirToken } = preparar(t, { turnstile: w });
  await assert.rejects(pedirToken());
  w.falla = false;
  assert.equal(await pedirToken(), "t1");
  assert.deepEqual([w.dibujos, w.resets], [1, 1]);
});

test("un error del widget que se recupera solo no se informa", async (t) => {
  const w = widget({ falla: true });
  const { pedirToken } = preparar(t, { turnstile: w });
  const pedido = pedirToken();
  await pausa(10);
  w.falla = false;
  w.reset();
  assert.equal(await pedido, "t1");
  await pausa(50);
});

test("sin Turnstile configurado no espera ni verifica", async (t) => {
  preparar(t);
  globalThis.MP_FORMULARIO = {};
  assert.equal(await crearVerificacion({ doc: {}, caja: {} })(), "");
});

/* Chat completo, sin Turnstile: `inicios` dice cómo termina cada intento de abrir la conversación. */
function chat(t, inicios) {
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({}) }));
  const crear = () => ({
    hijos: [], hidden: false, dataset: {}, oyentes: {}, value: "", textContent: "",
    appendChild(h) { this.hijos.push(h); },
    replaceChildren() { this.hijos = []; },
    setAttribute() {}, focus() {}, querySelector: () => null,
    addEventListener(e, f) { this.oyentes[e] = f; },
  });
  const [raiz, abrir, panel, lista, botones, form, campo] = Array.from({ length: 7 }, crear);
  raiz.dataset.habilitado = "true";
  panel.hidden = true;
  const partes = {
    ".mp-asistente__panel": panel, ".mp-asistente__mensajes": lista,
    ".mp-asistente__opciones": botones, form,
  };
  raiz.querySelector = (s) => partes[s] || null;
  form.querySelector = (s) => (s === "input" ? campo : null);
  const doc = {
    body: {}, createElement: crear, querySelectorAll: () => [],
    getElementById: (id) => (id === "mp-asistente" ? raiz : abrir),
  };
  const c = { pedidos: 0, id: null };
  const decir = (texto) => ({ error: false, texto, opciones: [], estado: "pedido" });
  montar(doc, {
    get id() { return c.id; },
    async iniciar() {
      if (inicios[c.pedidos++] !== "ok") return { error: true };
      c.id = "x";
      return decir("¡Hola!");
    },
    decir: async () => (c.id ? decir("¿Medida?") : { error: true }),
  });
  c.clic = async () => { abrir.oyentes.click(); await vuelta(); };
  c.escribir = async () => {
    campo.value = "2000 bolsas";
    form.oyentes.submit({ preventDefault() {} });
    await vuelta();
  };
  c.textos = () => lista.hijos.map((h) => h.textContent);
  return c;
}

test("cerrar y volver a abrir intenta conectar de nuevo", async (t) => {
  const c = chat(t, ["falla", "ok"]);
  await c.clic();
  assert.deepEqual(c.textos(), ["No pudimos conectar con el chat en este momento."]);
  await c.clic();
  await c.clic();
  assert.equal(c.textos().at(-1), "¡Hola!");
  await c.clic();
  await c.clic();
  assert.equal(c.pedidos, 2, "conectado, no vuelve a crear la conversación");
});

test("mandar un mensaje después de la falla conecta y lo responde", async (t) => {
  const c = chat(t, ["falla", "ok"]);
  await c.clic();
  await c.escribir();
  assert.deepEqual(c.textos().slice(1), ["2000 bolsas", "¡Hola!", "¿Medida?"]);
});
