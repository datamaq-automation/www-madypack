// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/formato_unidades.test.mjs
/* El total se escribe en cada tecla: el formato no puede cargar los datos del idioma (#138). */
import test from "node:test";
import assert from "node:assert/strict";
import { formatearUnidades, textoDelTotal } from "../../../static/js/cotizacion/formulario.js";

test("los miles se ven igual que con toLocaleString('es-AR')", () => {
  for (const n of [0, 5, 999, 1000, 1500, 9999, 10000, 123456, 999999, 1000000, 1234567890]) {
    assert.equal(formatearUnidades(n), n.toLocaleString("es-AR"));
  }
});

test("escribir una cantidad no usa toLocaleString", (t) => {
  t.mock.method(Number.prototype, "toLocaleString", () => { throw new Error("carga los datos del idioma"); });
  assert.equal(
    textoDelTotal(500, 1000),
    "Total: 500 unidades. El pedido mínimo es de 1.000 unidades en total.",
  );
});
