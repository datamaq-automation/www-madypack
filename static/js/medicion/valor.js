// SPDX-License-Identifier: AGPL-3.0-or-later
/* Valor de la conversión del formulario (SPEC 09). Funciones puras, sin DOM: se prueban con Node.
 * El servidor responde en el POST: id_transaccion (id de la cotización) y valor_estimado
 * (ARS sin IVA, entero, o null si no hay precio). Sin valor, el evento sale sin value ni currency. */

const AUSENTE = (v) => v === undefined || v === null;

/* Datos del evento "pedido": el id de la transacción siempre, y el valor solo si existe. */
export function datosDePedido(datos) {
  const { id_transaccion, valor_estimado, ...resto } = datos || {};
  const salida = { ...resto };
  if (!AUSENTE(id_transaccion)) salida.transaction_id = String(id_transaccion);
  if (!AUSENTE(valor_estimado)) {
    salida.value = valor_estimado;
    salida.currency = 'ARS';
  }
  return salida;
}

/* Campos que pasan al dataLayer de GTM. Lista blanca: cualquier otro dato del evento se descarta. */
const CAMPOS_GTM = [
  'transaction_id',
  'value',
  'currency',
  'content_name',
  'file_name',
  'ubicacion',
  'form_name',
  'page_location',
  'cantidad_items',
  'tiene_precio',
  'motivo',
];

/* Datos del dataLayer para un evento de sitio (generate_lead, click_whatsapp, file_download). */
export function datosParaGtm(datos) {
  const salida = {};
  for (const campo of CAMPOS_GTM) {
    if (!AUSENTE(datos[campo])) salida[campo] = datos[campo];
  }
  return salida;
}

/* Campos extra de la conversión de Google Ads del formulario, a partir de datosDePedido. */
export function camposDeConversion(datosPedido) {
  const campos = {};
  if (!AUSENTE(datosPedido.transaction_id)) campos.transaction_id = datosPedido.transaction_id;
  if (!AUSENTE(datosPedido.value)) {
    campos.value = datosPedido.value;
    campos.currency = datosPedido.currency;
  }
  return campos;
}
