// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador de verificación anti-robots (Cloudflare Turnstile). */

import { esClaveTurnstileValida } from './validacion.js';

export function iniciarVerificacion({ doc = document, win = window, alCompletar }) {
  const clave = (win.MP_FORMULARIO || {}).turnstileSitekey || '';
  if (!esClaveTurnstileValida(clave)) return null;

  const caja = doc.getElementById('mp-verificacion');
  if (!caja) return null;
  let widget = null;
  caja.hidden = false;

  win.mpTurnstileListo = () => {
    const tema = doc.documentElement.getAttribute('data-theme');
    widget = win.turnstile.render(caja, {
      sitekey: clave,
      language: 'es',
      theme: tema === 'dark' || tema === 'light' ? tema : 'auto',
      'response-field-name': 'cf-turnstile-response',
      callback: () => {
        if (alCompletar) alCompletar();
      },
    });
  };

  const script = doc.createElement('script');
  script.src =
    'https://challenges.cloudflare.com/turnstile/v0/api.js?onload=mpTurnstileListo&render=explicit';
  script.async = true;
  doc.head.appendChild(script);

  return {
    lista: () => widget !== null && Boolean(win.turnstile && win.turnstile.getResponse(widget)),
    reiniciar: () => {
      if (widget !== null && win.turnstile) win.turnstile.reset(widget);
    },
  };
}
