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
  medicion.registrar('pedido', resumen);
  return { ok: true, resumen };
}
