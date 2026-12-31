// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_vencimiento.test.mjs
/* Al vencer la conversación el chat deja de consultar; una caída real sigue consultando. */
import test from "node:test";
import assert from "node:assert/strict";
import { crearConversacion } from "../../../static/js/asistente/cliente.js";
import { crearTransporte } from "../../../static/js/asistente/transporte.js";

const vuelta = () => new Promise((r) => setImmediate(r));

async function preparar(t) {
  const sockets = [], reportes = [], consultas = [];
  const conversacion = {
    id: "vieja",
    vencida: false,
    async mensajesOperador(desde) {
      consultas.push(this.id);
      return { mensajes: [], siguiente: desde, inexistente: this.vencida };
    },
  };
  const previos = ["WebSocket", "location"].map((k) => [k, Object.getOwnPropertyDescriptor(globalThis, k)]);
  Object.defineProperty(globalThis, "location", { value: { protocol: "https:", host: "x" }, configurable: true });
  Object.defineProperty(globalThis, "WebSocket", {
    value: class { constructor() { sockets.push(this); } close() {} }, configurable: true, writable: true,
  });
  t.after(() => previos.forEach(([k, d]) => (d ? Object.defineProperty(globalThis, k, d) : delete globalThis[k])));
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({ chatwoot_activo: true }) }));
  t.mock.timers.enable({ apis: ["setInterval"] });
  const transporte = crearTransporte({
    conversacion, estaOculto: () => false, alMensaje: () => {},
    alError: (tipo) => reportes.push(tipo), alAudioHabilitado: () => {},
  });
  await transporte.iniciar();
  const pasar = async (veces) => {
    for (let i = 0; i < veces; i += 1) { t.mock.timers.tick(4000); await vuelta(); }
  };
  return { transporte, conversacion, sockets, reportes, consultas, pasar };
}

test("cierre por vencimiento: no es caída, no consulta y no reconecta a esa conversación", async (t) => {
  const c = await preparar(t);
  c.sockets[0].onclose({ code: 1000 });
  await c.pasar(3);
  await c.transporte.iniciar();       // se vuelve a abrir el panel
  assert.deepEqual([c.reportes, c.consultas, c.sockets.length], [[], [], 1]);
  c.conversacion.id = "nueva";        // el mensaje siguiente abre otra
  await c.transporte.iniciar();
  assert.equal(c.sockets.length, 2);
});

test("caída real: se reporta y sigue consultando", async (t) => {
  const c = await preparar(t);
  c.sockets[0].onclose({ code: 1006 });
  await c.pasar(3);
  assert.deepEqual(c.reportes, ["websocket_caido"]);
  assert.equal(c.consultas.length, 3);
});

test("si vence mientras consulta, deja de consultar", async (t) => {
  const c = await preparar(t);
  c.sockets[0].onclose({ code: 1006 });
  c.conversacion.vencida = true;
  await c.pasar(3);
  assert.equal(c.consultas.length, 1);
});

test("una consulta sobre una conversación que no está lo dice, sin soltar el identificador", async () => {
  const conversacion = crearConversacion(async (url, cuerpo, metodo) => (metodo === "GET"
    ? { ok: false, inexistente: true } : { ok: true, id: "a", respuesta: {} }));
  await conversacion.iniciar("");
  assert.deepEqual(await conversacion.mensajesOperador(2), { mensajes: [], siguiente: 2, inexistente: true });
  assert.equal(conversacion.id, "a");   // el próximo envío recibe 404 y abre otra, como hoy
});
