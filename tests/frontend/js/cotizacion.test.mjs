import test from "node:test";
import assert from "node:assert/strict";
import {
  alcanzaMinimo,
  celularValido,
  lineasConCantidad,
  resumenPedido,
  textoTotal,
  totalUnidades,
} from "../../../static/js/cotizacion/dominio.js";

test("totalUnidades y lineasConCantidad suman solo enteros positivos", () => {
  assert.equal(totalUnidades(["500", "", "abc", "-10", "500"]), 1000);
  assert.equal(lineasConCantidad(["500", "", "abc", "0", "250"]), 2);
});

test("alcanzaMinimo y textoTotal respetan el mínimo pedido", () => {
  const fmt = (n) => n.toLocaleString("es-AR");
  assert.equal(alcanzaMinimo(["400", "599"], 1000), false);
  assert.equal(alcanzaMinimo(["400", "600"], 1000), true);
  assert.deepEqual(textoTotal([], fmt, 1000), { texto: "", bajo: false });
  assert.equal(textoTotal(["500"], fmt, 1000).bajo, true);
});

test("celularValido y resumenPedido cumplen reglas de dominio", () => {
  assert.equal(celularValido(""), true);
  assert.equal(celularValido("1234567"), false);
  assert.equal(celularValido("+54 9 11 1234-5678"), true);
  assert.deepEqual(resumenPedido(["300", "700"]), {
    tipos_de_bolsa: 2,
    unidades: 1000,
    content_name: "Cotización web",
  });
});
