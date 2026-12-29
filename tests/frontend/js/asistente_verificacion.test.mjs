// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_verificacion.test.mjs
/* Turnstile puede cargar después de abrir el chat, o no cargar: se espera, se avisa y se reintenta (#507). */
import test from "node:test";
import assert from "node:assert/strict";
import { montar } from "../../../static/js/asistente/asistente.js";
import { crearVerificacion } from "../../../static/js/asistente/verificacion.js";

const vuelta = () => new Promise((r) => setTimeout(r, 0));
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

function preparar(t, { turnstile, ...topes } = {}) {
  globalThis.MP_FORMULARIO = { turnstileSitekey: "1x00000000000000000000AA" };
  globalThis.turnstile = turnstile;
  t.after(() => { delete globalThis.MP_FORMULARIO; delete globalThis.turnstile; });
  const scripts = [];
  const doc = { createElement: () => ({}), head: { appendChild: (s) => scripts.push(s) } };
  const caja = { hidden: true };
  return { scripts, caja, pedirToken: crearVerificacion({ doc, caja, esperaMs: 40, cadaMs: 5, ...topes }) };
}

/* Widget de prueba: entrega un token distinto en cada pedido, salvo que `falla` diga lo contrario. */
function widget({ falla = false, mudo = false } = {}) {
  let n = 0;
  const w = { falla, mudo, dibujos: 0, resets: 0 };
  const responder = () => setTimeout(() => {
    if (w.mudo) return;
    if (w.falla) w.opciones["error-callback"]();
    else w.opciones.callback(`t${++n}`);
  }, 0);
  w.render = (_, o) => { w.opciones = o; w.dibujos += 1; responder(); return "w0"; };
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

test("un widget que nunca responde corta en el tope y se puede reintentar", async (t) => {
  const w = widget({ mudo: true });
  const { pedirToken, caja } = preparar(t, { turnstile: w });
  await assert.rejects(pedirToken());
  assert.equal(caja.hidden, true);
  w.mudo = false;
  assert.equal(await pedirToken(), "t1");
});

test("el tope no corta a quien está resolviendo un desafío; si el desafío vence, sí", async (t) => {
  const w = widget({ mudo: true });
  const { pedirToken } = preparar(t, { turnstile: w });
  const resuelto = pedirToken();
  await pausa(5);
  w.opciones["before-interactive-callback"]();
  await pausa(80);
  w.opciones.callback("humano");
  assert.equal(await resuelto, "humano");
  const vencido = pedirToken();
  await pausa(5);
  w.opciones["before-interactive-callback"]();
  w.opciones["timeout-callback"]();
  await assert.rejects(vencido);
});

/* Repite `avisos` cada 10 ms, menos que el tope de 40. Dice si el pedido terminó antes de 200 ms. */
async function cortaRepitiendo(t, topes, ...avisos) {
  const w = widget({ mudo: true });
  const { pedirToken } = preparar(t, { turnstile: w, ...topes });
  const pedido = pedirToken().then(() => "token", () => "cortó");
  await pausa(0);
  const repetir = setInterval(() => avisos.forEach((a) => w.opciones[a]()), 10);
  const fin = await Promise.race([pedido, pausa(200).then(() => "sigue esperando")]);
  clearInterval(repetir);
  w.opciones.callback("fin");
  return fin;
}

test("los errores repetidos no reinician el tope", async (t) => {
  assert.equal(await cortaRepitiendo(t, {}, "error-callback"), "cortó");
});

test("desafíos y errores que se alternan cortan en el límite total", async (t) => {
  const avisos = ["error-callback", "before-interactive-callback"];
  assert.equal(await cortaRepitiendo(t, { totalMs: 100 }, ...avisos), "cortó");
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

/* Chat completo. `inicios` dice cómo termina cada intento; con Turnstile, el servidor exige token. */
function chat(t, inicios, { conTurnstile = false } = {}) {
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({}) }));
  if (conTurnstile) preparar(t);
  const doc = { body: {}, querySelectorAll: () => [], head: { appendChild() {} } };
  const crear = () => ({
    hijos: [], hidden: false, dataset: {}, oyentes: {}, value: "", textContent: "",
    set disabled(v) { if (v && doc.activeElement === this) doc.activeElement = doc.body; },
    appendChild(h) { h.padre = this; this.hijos.push(h); },
    replaceChildren() { this.hijos = []; },
    remove() { this.padre.hijos = this.padre.hijos.filter((h) => h !== this); },
    setAttribute() {}, focus() { doc.activeElement = this; }, querySelector: () => null,
    addEventListener(e, f) { this.oyentes[e] = f; },
  });
  const [raiz, abrir, panel, lista, botones, form, campo, enviar, caja] = Array.from({ length: 9 }, crear);
  raiz.dataset.habilitado = "true";
  panel.hidden = true;
  const partes = {
    ".mp-asistente__panel": panel, ".mp-asistente__mensajes": lista,
    ".mp-asistente__opciones": botones, ".mp-asistente__verificacion": caja, form,
  };
  raiz.querySelector = (s) => partes[s] || null;
  form.querySelector = (s) => ({ input: campo, 'button[type="submit"]': enviar })[s] || null;
  doc.createElement = crear;
  doc.getElementById = (id) => (id === "mp-asistente" ? raiz : abrir);
  const c = { doc, panel, campo, enviar, pedidos: 0, id: null };
  const decir = (texto) => ({ error: false, texto, opciones: [], estado: "pedido" });
  montar(doc, {
    get id() { return c.id; },
    async iniciar(token) {
      if (inicios[c.pedidos++] !== "ok" || (conTurnstile && !token)) return { error: true };
      c.id = "x";
      return decir("¡Hola!");
    },
    decir: async () => (c.id ? decir("¿Medida?") : { error: true }),
  }, { avisoMs: 5, esperaMs: 60, cadaMs: 5 });
  c.clic = async () => { abrir.oyentes.click(); await vuelta(); };
  c.escribir = async (texto = "2000 bolsas") => {
    campo.value = texto;
    form.oyentes.submit({ preventDefault() {} });
    await vuelta();
  };
  c.escape = () => panel.oyentes.keydown({ key: "Escape", preventDefault() {} });
  c.textos = () => lista.hijos.map((h) => h.textContent);
  return c;
}

const SIN_CONEXION = "No pudimos conectar con el chat en este momento.";

test("con Turnstile que llega tarde, el chat avisa que conecta y después responde", async (t) => {
  const c = chat(t, ["ok"], { conTurnstile: true });
  await c.clic();
  await pausa(15);
  assert.deepEqual(c.textos(), ["Conectando…"]);
  globalThis.turnstile = widget();
  await pausa(25);
  assert.deepEqual(c.textos(), ["¡Hola!"]);
  await c.escribir();
  assert.deepEqual(c.textos(), ["¡Hola!", "2000 bolsas", "¿Medida?"]);
});

test("escribir mientras conecta no pierde el foco ni lo escrito, y Escape cierra", async (t) => {
  const c = chat(t, ["ok"], { conTurnstile: true });
  await c.clic();
  c.enviar.focus();
  await c.escribir();
  assert.equal(c.doc.activeElement, c.campo);
  await c.escribir("otra consulta");
  assert.equal(c.campo.value, "otra consulta");
  c.escape();
  assert.equal(c.panel.hidden, true);
  await pausa(90);
});

test("si no conecta, avisa una sola vez y lo escrito vuelve al campo", async (t) => {
  const c = chat(t, ["ok"], { conTurnstile: true });
  await c.clic();
  await c.escribir();
  await pausa(90);
  assert.deepEqual(c.textos(), [SIN_CONEXION]);
  assert.equal(c.campo.value, "2000 bolsas");
  globalThis.turnstile = widget();
  await c.escribir(c.campo.value);
  await pausa(10);
  assert.deepEqual(c.textos().slice(1), ["2000 bolsas", "¡Hola!", "¿Medida?"]);
});

test("cerrar y volver a abrir intenta conectar de nuevo", async (t) => {
  const c = chat(t, ["falla", "ok"]);
  await c.clic();
  assert.deepEqual(c.textos(), [SIN_CONEXION]);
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

test("si el formulario todavía no pidió el script, el chat se lo pide y no agrega otro", async (t) => {
  const { pedirToken, scripts } = preparar(t);
  t.after(() => { delete globalThis.mpPedirTurnstile; });
  let pedidos = 0;
  globalThis.mpPedirTurnstile = () => { pedidos += 1; globalThis.turnstile = widget(); };
  assert.equal(await pedirToken(), "t1");
  assert.equal(await pedirToken(), "t2");
  assert.deepEqual([pedidos, scripts.length], [1, 0]);
});
