// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/cantidades_compartidas.test.mjs
/* El navegador y el servidor leen la cantidad con la misma regla (#526). La tabla la comparte
 * tests/unit/domain/test_cotizacion.py. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { unidadesDe } from "../../../static/js/cotizacion/dominio.js";
import { mensajeDeCampo } from "../../../static/js/cotizacion/formulario.js";

const casos = JSON.parse(readFileSync(new URL("../../casos/cantidades.json", import.meta.url), "utf8"));
const mensaje = (value) => mensajeDeCampo({ name: "bolsas[0][cantidad]", value, validity: { valid: true } });

test("lo que acepta el servidor vale lo mismo en el navegador", () => {
  for (const [escrita, unidades] of Object.entries(casos.validas)) {
    assert.equal(unidadesDe(escrita), unidades, escrita);
    assert.equal(mensaje(escrita), "", escrita);
  }
});

test("lo que rechaza el servidor también lo frena el navegador", () => {
  for (const escrita of casos.rechazadas) assert.notEqual(mensaje(escrita), "", escrita);
});
