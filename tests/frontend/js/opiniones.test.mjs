import test from "node:test";
import assert from "node:assert/strict";
import {
  esUrlSegura,
  filtrarResenasValidas,
  formatearResumen,
  normalizarEstrellas,
} from "../../../static/js/opiniones/dominio.js";

test("normalizarEstrellas acota entre 0 y 5", () => {
  assert.equal(normalizarEstrellas(-2), 0);
  assert.equal(normalizarEstrellas(4.6), 5);
  assert.equal(normalizarEstrellas("3.2"), 3);
});

test("filtrarResenasValidas y formatearResumen", () => {
  const datos = {
    resenas: [
      { texto: "Muy bueno", autor: "Ana" },
      { texto: "", autor: "SinTexto" },
      { texto: "Excelente", autor: "Luis" },
    ],
  };
  assert.equal(filtrarResenasValidas(datos, 1).length, 1);
  assert.equal(formatearResumen(0, 10), null);
  assert.match(formatearResumen(4.8, 120), /4[,.]8 de 5 estrellas/);
});

test("esUrlSegura exige https", () => {
  assert.equal(esUrlSegura("https://madypack.com.ar"), true);
  assert.equal(esUrlSegura("http://madypack.com.ar"), false);
  assert.equal(esUrlSegura(""), false);
});
