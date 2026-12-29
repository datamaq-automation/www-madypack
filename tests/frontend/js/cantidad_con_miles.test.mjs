// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/cantidad_con_miles.test.mjs
/* «1.500» es mil quinientos: vale lo mismo en el total, en la validación y en lo que se envía (#524). */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { totalUnidades } from "../../../static/js/cotizacion/dominio.js";
import { enviarCotizacion } from "../../../static/js/cotizacion/envio.js";
import { formatearUnidades, mensajeDeCampo } from "../../../static/js/cotizacion/formulario.js";
import { resumirPedido } from "../../../static/js/cotizacion/validacion.js";

const mensaje = (value) => mensajeDeCampo({ name: "bolsas[0][cantidad]", value, validity: { valid: true } });

test("con punto de miles o sin él, la cantidad es la misma", () => {
  for (const [texto, unidades] of [["1500", 1500], ["1.500", 1500], [" 12.000 ", 12000], ["1.250.000", 1250000]]) {
    assert.equal(mensaje(texto), "", texto);
    assert.deepEqual(resumirPedido([texto], 1000), { total: unidades, tipos: 1, cumpleMinimo: true });
    assert.equal(totalUnidades([texto]), unidades);
  }
});

test("lo ambiguo no se adivina: no suma y pide un número entero", () => {
  for (const texto of ["1.5", "1,5", "1,500", "1.50", "15.00", "1.5000", "1500.000", "0.500", "1.500,00", "."]) {
    assert.equal(mensaje(texto), "Ingresá un número entero.", texto);
    assert.deepEqual(resumirPedido([texto], 1000), { total: 0, tipos: 0, cumpleMinimo: false });
  }
});

test("vacío, cero, negativo y texto conservan sus mensajes", () => {
  assert.equal(mensaje("  "), "Ingresá la cantidad.");
  assert.equal(mensaje("0"), "Ingresá una cantidad mayor a 0.");
  assert.equal(mensaje("-5"), "Ingresá una cantidad mayor a 0.");
  for (const texto of ["mil", "1500 u", "1e3"]) assert.equal(mensaje(texto), "Ingresá solo números.", texto);
});

/* Envía el formulario con esas cantidades y devuelve las que salen hacia el servidor. */
async function enviar(t, cantidades) {
  const campos = cantidades.map((value, i) => ({ name: `bolsas[${i}][cantidad]`, value }));
  const original = globalThis.FormData;
  globalThis.FormData = class extends Map {
    constructor(form) { super(form.campos.map((c) => [c.name, c.value])); }
  };
  t.after(() => { globalThis.FormData = original; });
  let enviado;
  await enviarCotizacion({
    form: { action: "/api/cotizaciones", campos },
    started: {},
    startTime: 0,
    lineas: { todas: () => campos, cantidad: (c) => c },
    vista: { fijarEnviando() {}, mostrarFallo() {} },
    fetchFn: async (_, { body }) => { enviado = [...body.values()]; return { json: async () => ({ ok: false }) }; },
    track() {},
    debug() {},
  });
  return enviado;
}

test("el servidor recibe el mismo número que muestra el total", async (t) => {
  const escritas = ["1.500", " 2000 "];
  const enviado = await enviar(t, escritas);
  assert.deepEqual(enviado, ["1500", "2000"]);
  const { total } = resumirPedido(escritas, 1000);
  assert.equal(formatearUnidades(total), "3.500");
  assert.equal(enviado.reduce((suma, c) => suma + Number(c), 0), total);
});

test("una cantidad enorme sale con sus cifras, no como 1e+22", async (t) => {
  const enorme = `1${"0".repeat(22)}`;
  assert.deepEqual(await enviar(t, [enorme]), [enorme]);
});

test("el campo es de texto: con type=number el navegador cambia lo escrito", () => {
  const html = readFileSync(new URL("../../../public/index.html", import.meta.url), "utf8");
  const campo = html.match(/<input[^>]*id="mp-l0-cantidad"[^>]*>/)[0];
  assert.match(campo, /type="text" inputmode="numeric"/);
});
