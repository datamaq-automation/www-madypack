// SPDX-License-Identifier: AGPL-3.0-or-later
// tests/frontend/js/tema.test.mjs
/* Cambio de tema (static/js/sitio/tema.js): los íconos del otro tema se piden antes de mostrarlo. */
import test from "node:test";
import assert from "node:assert/strict";
import { cargarIconos, iniciarTema } from "../../../static/js/sitio/tema.js";

function icono(cargado) {
  const img = { complete: cargado, naturalWidth: cargado ? 20 : 0, loading: "lazy", pedidos: 0 };
  img.promesa = new Promise((ok, mal) => {
    img.llega = () => { img.complete = true; img.naturalWidth = 20; ok(); };
    img.falla = () => mal(new Error("red"));
  });
  img.decode = () => { img.pedidos += 1; return img.promesa; };
  return img;
}

function escenario(pares) {
  const claros = pares.map(([claro]) => claro);
  const oscuros = pares.map(([, oscuro]) => oscuro);
  pares.forEach(([claro, oscuro]) => {
    const padre = { querySelector: (s) => (s === ".mp-only-light" ? claro : oscuro) };
    claro.parentElement = padre;
    oscuro.parentElement = padre;
  });
  const attrs = {};
  const oyentes = {};
  const toggle = { addEventListener: (e, f) => { oyentes[e] = f; }, setAttribute() {} };
  const doc = {
    documentElement: { getAttribute: (k) => attrs[k] || null, setAttribute: (k, v) => { attrs[k] = v; } },
    querySelector: () => toggle,
    querySelectorAll: (s) => (s === ".mp-only-light" ? claros : oscuros),
  };
  const guardado = {};
  const relojes = [];
  const win = {
    localStorage: { setItem: (k, v) => { guardado[k] = v; } },
    setTimeout: (f) => relojes.push(f),
    clearTimeout() {},
  };
  iniciarTema(doc, win);
  return { doc, attrs, oyentes, guardado, relojes };
}

test("el tema cambia recién cuando llegaron los íconos del otro", async () => {
  const oscuro = icono(false);
  const { attrs, oyentes, guardado } = escenario([[icono(true), oscuro]]);
  const clic = oyentes.click();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(attrs["data-theme"], undefined);
  assert.equal(oscuro.loading, "eager");
  oscuro.llega();
  await clic;
  assert.equal(attrs["data-theme"], "dark");
  assert.equal(guardado["madypack-theme"], "dark");
});

test("un ícono que falla o una red caída no bloquean el botón", async () => {
  const roto = icono(false);
  const a = escenario([[icono(true), roto]]);
  const clicA = a.oyentes.click();
  roto.falla();
  await clicA;
  assert.equal(a.attrs["data-theme"], "dark");

  const b = escenario([[icono(true), icono(false)]]);
  const clicB = b.oyentes.click();
  b.relojes.forEach((vencer) => vencer());
  await clicB;
  assert.equal(b.attrs["data-theme"], "dark");
});

test("no pide los íconos lejanos ni los que ya están", async () => {
  const lejano = icono(false);
  const listo = icono(true);
  const { doc } = escenario([[icono(false), lejano], [icono(true), listo]]);
  await cargarIconos(doc, "dark");
  assert.equal(lejano.pedidos + listo.pedidos, 0);
  assert.equal(lejano.loading, "lazy");
});

test("un segundo clic durante la espera no cambia el tema dos veces", async () => {
  const oscuro = icono(false);
  const { attrs, oyentes } = escenario([[icono(true), oscuro]]);
  const clic = oyentes.click();
  await oyentes.click();
  oscuro.llega();
  await clic;
  assert.equal(attrs["data-theme"], "dark");
});

test("acercarse al botón ya pide los íconos, sin cambiar el tema", () => {
  const oscuro = icono(false);
  const { attrs, oyentes } = escenario([[icono(true), oscuro]]);
  oyentes.pointerenter();
  assert.equal(oscuro.pedidos, 1);
  assert.equal(attrs["data-theme"], undefined);
});
