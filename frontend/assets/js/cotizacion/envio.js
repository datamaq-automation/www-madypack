/* Caso de uso: enviar la cotización y registrar el evento "pedido".
 * No conoce el DOM ni las herramientas de medición: recibe ambas por parámetro.
 * La medición nunca decide si el pedido se envió: si falla, el envío ya quedó hecho. */

import { resumenPedido } from './dominio.js';

/* Respuesta exitosa del backend: el pedido quedó guardado. Cualquier otra cosa es un fallo. */
export function esExitoso(respuesta) {
  return Boolean(respuesta && respuesta.ok === true);
}

/* Envía el formulario. `cliente.enviar(url, cuerpo)` devuelve la respuesta ya leída como JSON.
 * `medicion.registrar(nombre, datos)` no lanza errores (eso lo garantiza medicion.js).
 * Devuelve { ok, resumen }: resumen es lo que se registró, para pruebas y depuración. */
export async function enviarPedido({ url, cuerpo, cantidades, cliente, medicion }) {
  const respuesta = await cliente.enviar(url, cuerpo);
  if (!esExitoso(respuesta)) {
    return { ok: false, resumen: null };
  }
  const resumen = resumenPedido(cantidades);
  /* SPEC 09: el servidor responde id_transaccion y valor_estimado (null si no hay precio). Se pasan al
   * evento tal cual; medicion/valor.js decide qué mandar. Sin ellos, el resumen no cambia. */
  if (respuesta.id_transaccion !== undefined && respuesta.id_transaccion !== null) {
    resumen.id_transaccion = respuesta.id_transaccion;
  }
  if (respuesta.valor_estimado !== undefined && respuesta.valor_estimado !== null) {
    resumen.valor_estimado = respuesta.valor_estimado;
  }
  medicion.registrar('pedido', resumen);
  return { ok: true, resumen };
}
