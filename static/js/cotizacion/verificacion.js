// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador de verificación anti-robots (Cloudflare Turnstile). */

import { esClaveTurnstileValida } from './validacion.js';

/* Cuánto esperar al widget antes de darlo por caído (script bloqueado o red lenta). */
const TIEMPO_MAXIMO_MS = 8000;

/*
 * Estados: 'cargando' (el script todavía no respondió), 'pendiente' (el widget está, sin resolver),
 * 'resuelto' (hay token) y 'fallo' (script bloqueado, error del widget o sin respuesta a tiempo).
 * Con 'fallo' el envío sigue sin token: decide el servidor (ver _verificar_humano).
 */
export function iniciarVerificacion({
  doc = document,
  win = window,
  alCompletar,
  tiempoMaximoMs = TIEMPO_MAXIMO_MS,
}) {
  const clave = (win.MP_FORMULARIO || {}).turnstileSitekey || '';
  if (!esClaveTurnstileValida(clave)) return null;

  const caja = doc.getElementById('mp-verificacion');
  if (!caja) return null;
  let widget = null;
  let fallo = false;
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

  const lista = () => widget !== null && Boolean(win.turnstile && win.turnstile.getResponse(widget));

  return {
    lista,
    estado: () => {
      if (fallo) return 'fallo';
      if (widget === null) return 'cargando';
      return lista() ? 'resuelto' : 'pendiente';
    },
    reiniciar: () => {
      if (widget !== null && win.turnstile) win.turnstile.reset(widget);
    },
  };
}
