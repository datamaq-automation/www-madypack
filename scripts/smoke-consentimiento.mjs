#!/usr/bin/env node
/* Smoke manual del consentimiento de cookies con un navegador real (Chrome o Chromium headless).
 * No corre en CI: las pruebas automáticas están en backend/tests/frontend/test_consentimiento_js.py.
 *
 * Uso:
 *   CHROME_BIN=/ruta/al/chrome-headless-shell node scripts/smoke-consentimiento.mjs
 *   SMOKE_URL=http://127.0.0.1:8765/index.html?probar-medicion=1   (opcional)
 *
 * La página debe servir medicion-config.js con IDs reales o de prueba (no con los marcadores),
 * porque sin IDs el módulo no carga nada y el resultado no prueba nada. Para eso: copiar frontend/
 * a una carpeta temporal, reemplazar los marcadores y servirla con cualquier servidor estático.
 *
 * Sale con código 0 si: sin decisión y con "Rechazar" no hay ninguna request de medición;
 * con "Aceptar" sí la hay. */
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = process.env.CHROME_BIN;
if (!CHROME) {
  console.error('Definí CHROME_BIN con la ruta a Chrome o Chromium headless.');
  process.exit(2);
}
const URL_PRUEBA = process.env.SMOKE_URL || 'http://127.0.0.1:8765/index.html?probar-medicion=1';
const PORT = Number(process.env.SMOKE_PORT || 9333);
const TAGS = /googletagmanager\.com|connect\.facebook\.net|google-analytics\.com|googleadservices\.com|doubleclick\.net/;

const chrome = spawn(CHROME, [
  '--no-sandbox',
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${mkdtempSync(join(tmpdir(), 'smoke-consent-'))}`,
  '--disable-gpu',
  'about:blank',
], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let destino;
for (let i = 0; i < 100 && !destino; i++) {
  await sleep(200);
  try {
    const lista = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
    destino = lista.find((t) => t.type === 'page');
  } catch { /* todavía no arrancó */ }
}
if (!destino) { console.error('Chrome no arrancó.'); chrome.kill(); process.exit(1); }

const ws = new WebSocket(destino.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let seq = 0;
const pendientes = new Map();
const requests = [];
const escuchas = [];
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pendientes.has(m.id)) { pendientes.get(m.id)(m); pendientes.delete(m.id); }
  if (m.method === 'Network.requestWillBeSent') requests.push(m.params.request.url);
  for (const l of escuchas) l(m);
};
const enviar = (method, params = {}) => new Promise((r) => {
  const id = ++seq;
  pendientes.set(id, r);
  ws.send(JSON.stringify({ id, method, params }));
});
const evaluar = async (expresion) => (await enviar('Runtime.evaluate', { expression: expresion, returnByValue: true })).result?.result?.value;
const cargada = () => new Promise((r) => escuchas.push((m) => { if (m.method === 'Page.loadEventFired') r(); }));

await enviar('Page.enable');
await enviar('Network.enable');

async function escenario(nombre, accion) {
  const antes = requests.length;
  const carga = cargada();
  await enviar('Page.navigate', { url: URL_PRUEBA });
  await carga;
  await sleep(1500);
  if (accion) await evaluar(accion);
  await sleep(3000);
  const tags = requests.slice(antes).filter((u) => TAGS.test(u));
  const estado = await evaluar(`({gtag: typeof window.gtag, fbq: typeof window.fbq, dataLayer: Array.isArray(window.dataLayer) ? window.dataLayer.length : 'ausente'})`);
  console.log(`\n== ${nombre}`);
  console.log('estado:', JSON.stringify(estado));
  console.log('requests de medición:', tags.length ? tags.map((u) => u.split('?')[0]).join(' | ') : 'ninguna');
  return tags;
}

await evaluar('localStorage.clear()');
const sinDecision = await escenario('1. Sin decisión', null);
await evaluar('localStorage.clear()');
const rechazo = await escenario('2. Rechazar', `document.querySelector('.js-consent[data-consent="no"]').click()`);
await evaluar('localStorage.clear()');
const acepta = await escenario('3. Aceptar', `document.querySelector('.js-consent[data-consent="si"]').click()`);

const ok = sinDecision.length === 0 && rechazo.length === 0 && acepta.length > 0;
console.log(`\nRESULTADO: ${ok ? 'OK' : 'FALLA'}`);
ws.close();
chrome.kill();
process.exit(ok ? 0 : 1);
