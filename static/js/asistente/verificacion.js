// SPDX-License-Identifier: AGPL-3.0-or-later
/* Token de Turnstile para abrir el chat (#507). El script es el del formulario de cotización: se pide si
 * todavía no se cargó, y puede llegar después de abrir el chat o no llegar. Se espera con un tope y cada
 * pedido se puede repetir. */

import { esClaveTurnstileValida } from '../cotizacion/validacion.js';

const URL_TURNSTILE = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

/* Límite de todo el pedido, desafíos incluidos: nada lo reinicia. Turnstile avisa antes si un desafío vence. */
const TOTAL_MS = 120000;

/* Devuelve pedirToken(): el token, '' si el sitio no usa Turnstile, o un rechazo si no se pudo verificar. */
export function crearVerificacion({ doc, caja, esperaMs = 8000, cadaMs = 200, totalMs = TOTAL_MS }) {
  const clave = (globalThis.MP_FORMULARIO || {}).turnstileSitekey || '';
  let widget = null;
  let pendiente = null;
  let reloj = null;   // espera sin desafío; null mientras la persona resuelve uno
  let total = null;
  let agotado = false;

  async function esperarTurnstile() {
    if (globalThis.turnstile) return;
    if (globalThis.mpPedirTurnstile) globalThis.mpPedirTurnstile();
    if (agotado) {
      /* Reintento: si el script falló, no vuelve a cargarse solo. */
      const script = doc.createElement('script');
      script.src = URL_TURNSTILE;
      script.async = true;
      doc.head.appendChild(script);
    }
    for (let pasado = 0; pasado < esperaMs; pasado += cadaMs) {
      await new Promise((seguir) => { setTimeout(seguir, cadaMs); });
      if (globalThis.turnstile) return;
    }
    agotado = true;
    throw new Error('Turnstile no cargó a tiempo');
  }

  function parar() {
    clearTimeout(reloj);
    reloj = null;
  }
  function terminar() {
    parar();
    clearTimeout(total);
    caja.hidden = true;
  }
  function rechazar() {
    terminar();
    pendiente.rechazar(new Error('Turnstile no pudo verificar'));
  }
  function limitar() {
    parar();
    reloj = setTimeout(rechazar, esperaMs);
  }

  function dibujar() {
    limitar();   // el widget puede cargar y no responder nunca
    clearTimeout(total);
    total = setTimeout(rechazar, totalMs);
    if (widget !== null) {
      globalThis.turnstile.reset(widget);   // cada token sirve una sola vez
      return;
    }
    widget = globalThis.turnstile.render(caja, {
      sitekey: clave,
      language: 'es',
      callback: (token) => {
        terminar();
        pendiente.resolver(token);
      },
      'before-interactive-callback': parar,
      'after-interactive-callback': limitar,
      'timeout-callback': rechazar,
      /* Turnstile reintenta solo: se le da el tope antes de avisar. Otro error no lo reinicia. */
      'error-callback': () => { if (reloj === null) limitar(); },
    }) ?? null;
  }

  return async function pedirToken() {
    if (!esClaveTurnstileValida(clave) || !caja) return '';
    await esperarTurnstile();
    caja.hidden = false;
    return new Promise((resolver, fallar) => {
      pendiente = { resolver, rechazar: fallar };
      dibujar();
    });
  };
}
