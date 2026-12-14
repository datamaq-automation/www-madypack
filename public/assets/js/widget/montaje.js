// SPDX-License-Identifier: AGPL-3.0-or-later
// Widget de Chatwoot (épica #580). Solo se monta si el backend expone un widget (modo asistido con
// URL y token) y el token tiene formato válido. En modo directo, no hace nada.
// Diseño y reglas: docs/widget-chatwoot/DISENO.md y docs/widget-chatwoot/montaje.js.

const PATRON_TOKEN = /^[A-Za-z0-9_-]{8,128}$/;

export function debeMontar(widget, token) {
  return Boolean(widget && widget.url) && PATRON_TOKEN.test(token || '');
}

export function scriptDelSdk(url) {
  return url.replace(/\/+$/, '') + '/packs/js/sdk.js';
}

// Monta el widget. `token` viene de la plantilla del instalador; si falta algo, no hace nada.
export async function montarWidget(token) {
  let widget = null;
  try {
    const respuesta = await fetch('/api/configuracion', { headers: { Accept: 'application/json' } });
    widget = (await respuesta.json()).widget;
  } catch {
    return false;
  }
  if (!debeMontar(widget, token)) return false;
  const script = document.createElement('script');
  script.async = true;
  script.src = scriptDelSdk(widget.url);
  script.onload = () => {
    window.chatwootSDK.run({ websiteToken: token, baseUrl: widget.url.replace(/\/+$/, '') });
  };
  document.head.appendChild(script);
  return true;
}
