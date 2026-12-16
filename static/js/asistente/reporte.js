// SPDX-License-Identifier: AGPL-3.0-or-later
/* Reporte de errores técnicos del widget (T8d). Solo tipo de error, versión del JS y la marca de tiempo.
 * Sin texto del chat, sin identificadores del visitante ni de la conversación, sin terceros, y sin
 * depender del consentimiento de marketing (no lleva datos personales). Límite de frecuencia en el
 * cliente (una vez por tipo y minuto, y un máximo por sesión) y en el servidor. */

export const TIPOS_ERROR = Object.freeze(['envio_fallido', 'websocket_caido', 'respuesta_inesperada']);
export const VENTANA_MS = 60000;
export const MAXIMO_POR_SESION = 20;
export const RUTA_ERRORES = '/api/asistente/errores';

/* La versión sale del propio script: asistente.js se carga con ?v=<versión del commit> (base.html.j2). */
export function versionDelScript(urlModulo) {
  try {
    return new URL(urlModulo).searchParams.get('v') || 'sin-version';
  } catch {
    return 'sin-version';
  }
}

/* Devuelve reportar(tipo): true si se envió, false si se descartó (tipo desconocido o límite). */
export function crearReportador({ enviar, version, ahora = Date.now, ventana = VENTANA_MS, maximo = MAXIMO_POR_SESION }) {
  const ultimo = new Map();
  let enviados = 0;
  return function reportar(tipo) {
    if (!TIPOS_ERROR.includes(tipo) || enviados >= maximo) return false;
    const t = ahora();
    if (ultimo.has(tipo) && t - ultimo.get(tipo) < ventana) return false;
    ultimo.set(tipo, t);
    enviados += 1;
    try {
      enviar({ tipo, version, ts: t });
    } catch {
      /* el reporte nunca afecta al chat */
    }
    return true;
  };
}

/* Envío real: POST JSON sin credenciales, sin esperar respuesta y sin propagar errores. */
export function enviarReporteEnRed(cuerpo) {
  if (typeof globalThis.fetch !== 'function') return;
  globalThis.fetch(RUTA_ERRORES, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(cuerpo),
    keepalive: true,
  }).catch(() => {});
}
