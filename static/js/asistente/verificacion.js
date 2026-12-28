// SPDX-License-Identifier: AGPL-3.0-or-later
/* Token de Turnstile para abrir el chat (#507). El script lo carga el formulario de cotización: puede
 * llegar después de abrir el chat, o no llegar. Se espera con un tope y cada pedido se puede repetir. */

import { esClaveTurnstileValida } from '../cotizacion/validacion.js';

const URL_TURNSTILE = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

/* Devuelve pedirToken(): el token, '' si el sitio no usa Turnstile, o un rechazo si no se pudo verificar. */
export function crearVerificacion({ doc, caja, esperaMs = 8000, cadaMs = 200 }) {
  const clave = (globalThis.MP_FORMULARIO || {}).turnstileSitekey || '';
  let widget = null;
  let pendiente = null;
  let agotado = false;

  async function esperarTurnstile() {
    if (globalThis.turnstile) return;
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

  function dibujar() {
    if (widget !== null) {
      globalThis.turnstile.reset(widget);   // cada token sirve una sola vez
      return;
    }
    widget = globalThis.turnstile.render(caja, {
      sitekey: clave,
      language: 'es',
      callback: (token) => { caja.hidden = true; pendiente.resolver(token); },
      /* Turnstile reintenta solo: se le da el mismo tope antes de avisar. */
      'error-callback': () => {
        const { rechazar } = pendiente;
        setTimeout(() => rechazar(new Error('Turnstile no pudo verificar')), esperaMs);
      },
    }) ?? null;
  }

  return async function pedirToken() {
    if (!esClaveTurnstileValida(clave) || !caja) return '';
    await esperarTurnstile();
    caja.hidden = false;
    return new Promise((resolver, rechazar) => {
      pendiente = { resolver, rechazar };
      dibujar();
    });
  };
}
