// SPDX-License-Identifier: AGPL-3.0-or-later
/* WhatsApp de ventas desde MadyBot (T7). Funciones puras, sin DOM: el widget las usa para mostrar el
 * enlace y para leer su motivo; las pruebas en Node las ejecutan directamente.
 * El motivo viaja en el propio enlace (utm_content), así no hace falta un canal extra desde el servidor.
 * Solo se mide el enlace que genera MadyBot (utm_source=madybot). Ningún otro enlace del chat cuenta. */

export const EVENTO_WHATSAPP_MADYBOT = 'whatsapp_madybot';
export const MOTIVOS_WHATSAPP = [
  'precio_con_datos',
  'fuera_de_catalogo',
  'sin_precio',
  'no_entiende',
  'pedido_cliente',
  'calificado',
];
const BASE = 'https://api.whatsapp.com/send/';
// Enlaces de WhatsApp que el bot puede dejar en el texto: api.whatsapp.com y wa.me.
const EXPRESION = /https:\/\/(?:api\.whatsapp\.com\/send\/\?|wa\.me\/)[^\s]+/g;
/* Texto corto con el que el widget muestra el enlace. El href (y sus UTM) no cambia. */
export const TEXTO_ENLACE_WHATSAPP = 'Escribinos por WhatsApp';

function url(href) {
  try {
    return new URL(href);
  } catch {
    return null;
  }
}

/* ¿Es el enlace de WhatsApp de ventas que genera MadyBot? */
export function esEnlaceDeMadybot(href) {
  const u = url(href);
  return Boolean(u && u.origin + u.pathname === BASE && u.searchParams.get('utm_source') === 'madybot');
}

/* Motivo del enlace. Si falta o no está en la lista, «desconocido». */
export function motivoDelEnlace(href) {
  const u = url(href);
  const motivo = u ? u.searchParams.get('utm_content') : null;
  return MOTIVOS_WHATSAPP.includes(motivo) ? motivo : 'desconocido';
}

/* Parte un texto del bot en tramos de texto y enlaces de WhatsApp, para pintarlos como enlaces. */
export function partesDelTexto(texto) {
  const partes = [];
  let desde = 0;
  for (const m of String(texto || '').matchAll(EXPRESION)) {
    if (m.index > desde) partes.push({ tipo: 'texto', valor: texto.slice(desde, m.index) });
    partes.push({ tipo: 'enlace', valor: m[0] });
    desde = m.index + m[0].length;
  }
  if (desde < String(texto || '').length) partes.push({ tipo: 'texto', valor: texto.slice(desde) });
  return partes;
}

/* Paso del recorrido que manda el servidor -> evento del sitio. Los demás pasos no se miden acá. */
const EVENTO_DEL_PASO = { empezo: 'asistente_inicio', termino: 'lead_asistente', califico: 'asistente_califica' };

/* Eventos que faltan emitir: cada uno, una sola vez por conversación. `emitidos` se va anotando. */
export function eventosDePasos(pasos, emitidos) {
  const nuevos = String(pasos || '').split(',')
    .map((paso) => (Object.hasOwn(EVENTO_DEL_PASO, paso) ? EVENTO_DEL_PASO[paso] : ''))
    .filter((evento) => evento && !emitidos.has(evento));
  nuevos.forEach((evento) => emitidos.add(evento));
  return nuevos;
}

export function nuevoIdDeMedicion() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
