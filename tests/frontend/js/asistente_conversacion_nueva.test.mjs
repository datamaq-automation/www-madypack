// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_conversacion_nueva.test.mjs
/* Si la conversación ya no está en el servidor, el widget empieza otra y no queda trabado. */
import test from "node:test";
import assert from "node:assert/strict";
import { conReintento, crearConversacion, pedirJson } from "../../../static/js/asistente/cliente.js";
import { crearTransporte } from "../../../static/js/asistente/transporte.js";

test("un 404 suelta la conversación y la siguiente apertura usa una nueva", async (t) => {
  let n = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.endsWith("/mensajes")) return { status: 404, json: async () => ({ ok: false }) };
    n += 1;
    return { status: 200, json: async () => ({ ok: true, id: `c${n}`, respuesta: {} }) };
  });
  const c = crearConversacion(pedirJson);
  await c.iniciar("");
  const r = await c.decir("hola");
  assert.equal(r.inexistente, true);
  assert.equal(c.id, null);
  await c.iniciar("");
  assert.equal(c.id, "c2");
});

const vuelta = () => new Promise((r) => setTimeout(r, 0));

test("el transporte suelta el socket viejo y lee la conversación nueva desde cero", async (t) => {
  const sockets = [];
  class Socket {
    constructor(url) { this.url = url; this.cerrado = false; sockets.push(this); }
    close() { this.cerrado = true; }
  }
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({ chatwoot_activo: true }) }));
  globalThis.WebSocket = Socket;
  globalThis.location = { protocol: "https:", host: "sitio.test" };
  t.after(() => { delete globalThis.location; });
  const conversacion = { id: "vieja", mensajesOperador: async () => ({ mensajes: [], siguiente: 0 }) };
  const transporte = crearTransporte({ conversacion, estaOculto: () => false, alMensaje() {}, alAudioHabilitado() {} });
  await transporte.iniciar();
  sockets[0].onmessage({ data: JSON.stringify({ texto: "uno" }) });
  conversacion.id = "nueva";
  await transporte.iniciar();
  await vuelta();
  assert.equal(sockets[0].cerrado, true);
  assert.match(sockets[1].url, /\/nueva\/ws\?desde=0$/);
});

test("el reintento abre otra conversación una sola vez, para texto o audio", async () => {
  const respuestas = [{ inexistente: true }, { inexistente: false, texto: "ok" }];
  let aperturas = 0;
  const r = await conReintento(async () => respuestas.shift(), async () => { aperturas += 1; return true; });
  assert.equal(r.texto, "ok");
  assert.equal(aperturas, 1);
});
