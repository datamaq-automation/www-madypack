// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/asistente_conversacion_nueva.test.mjs
/* Si la conversación ya no está en el servidor, el widget empieza otra y no queda trabado. */
import test from "node:test";
import assert from "node:assert/strict";
import { crearConversacion, pedirJson } from "../../../static/js/asistente/cliente.js";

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
