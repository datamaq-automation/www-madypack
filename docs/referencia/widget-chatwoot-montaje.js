// Diseño del montaje del widget de Chatwoot (épica #580). NO se aplica todavía al sitio: se copia
// al árbol del sitio cuando haya autorización de frontend del dueño y la etiqueta en el PR.
// Reglas puras, sin DOM: el montaje real solo llama a estas funciones.

const PATRON_TOKEN = /^[A-Za-z0-9_-]{8,128}$/;

// `widget` es la respuesta de GET /api/configuracion: {url} o null (modo directo, o sin URL).
// `token` sale de la plantilla del instalador, y solo se usa si el widget se monta.
export function debeMontar(widget, token) {
  return Boolean(widget && widget.url) && PATRON_TOKEN.test(token || '');
}

// Script del SDK de Chatwoot, a partir de la URL base que expone el backend.
export function scriptDelSdk(url) {
  return url.replace(/\/+$/, '') + '/packs/js/sdk.js';
}
