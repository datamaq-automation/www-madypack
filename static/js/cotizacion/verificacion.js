// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador de verificación anti-robots (Cloudflare Turnstile). */

import { esClaveTurnstileValida } from './validacion.js';

/* Cuánto esperar al widget antes de darlo por caído (script bloqueado o red lenta). */
const TIEMPO_MAXIMO_MS = 8000;

/* A qué distancia del formulario se pide el script: una pantalla antes de que se vea. */
const MARGEN = '100% 0px';

/*
 * El script pesa 1,5 MB: se pide una sola vez, cuando la persona se acerca al formulario, entra con el
 * teclado, envía o abre el chat (que usa `mpPedirTurnstile`). Sin IntersectionObserver, al abrir la página.
 *
 * Estados: 'cargando' (el script todavía no respondió), 'pendiente' (el widget está, sin resolver),
 * 'resuelto' (hay token) y 'fallo' (script bloqueado, error del widget o sin respuesta a tiempo).
 * Con 'fallo' el envío sigue sin token: decide el servidor (ver _verificar_humano).
 */
export function iniciarVerificacion({
  doc = document,
  win = window,
  form = null,
  alCompletar,
  tiempoMaximoMs = TIEMPO_MAXIMO_MS,
}) {
  const clave = (win.MP_FORMULARIO || {}).turnstileSitekey || '';
  if (!esClaveTurnstileValida(clave)) return null;

  const caja = doc.getElementById('mp-verificacion');
  if (!caja) return null;
  let widget = null;
  let fallo = false;
  let pedido = false;
  caja.hidden = false;

  win.mpTurnstileListo = () => {
    const tema = doc.documentElement.getAttribute('data-theme');
    try {
      widget = win.turnstile.render(caja, {
        sitekey: clave,
        language: 'es',
        theme: tema === 'dark' || tema === 'light' ? tema : 'auto',
        'response-field-name': 'cf-turnstile-response',
        callback: () => {
          if (alCompletar) alCompletar();
        },
        'error-callback': () => {
          fallo = true;
        },
      });
    } catch {
      fallo = true;
    }
  };

  const pedir = () => {
    if (pedido) return;
    pedido = true;
    const script = doc.createElement('script');
    script.src =
      'https://challenges.cloudflare.com/turnstile/v0/api.js?onload=mpTurnstileListo&render=explicit';
    script.async = true;
    script.onerror = () => {
      fallo = true;
    };
    doc.head.appendChild(script);
    win.setTimeout(() => {
      if (widget === null) fallo = true;
    }, tiempoMaximoMs);
  };
  win.mpPedirTurnstile = pedir;

  if (form && win.IntersectionObserver) {
    const observador = new win.IntersectionObserver(
      (entradas) => {
        if (!entradas.some((e) => e.isIntersecting)) return;
        observador.disconnect();
        pedir();
      },
      { rootMargin: MARGEN },
    );
    observador.observe(form);
    form.addEventListener('focusin', pedir, { once: true });
  } else {
    pedir();
  }

  const lista = () => widget !== null && Boolean(win.turnstile && win.turnstile.getResponse(widget));

  return {
    lista,
    estado: () => {
      pedir();
      if (fallo) return 'fallo';
      if (widget === null) return 'cargando';
      return lista() ? 'resuelto' : 'pendiente';
    },
    reiniciar: () => {
      if (widget !== null && win.turnstile) win.turnstile.reset(widget);
    },
  };
}
