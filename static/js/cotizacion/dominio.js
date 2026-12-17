// SPDX-License-Identifier: AGPL-3.0-or-later
/* Reglas del pedido de cotización. Funciones puras: sin DOM, sin red, sin medición. El mínimo del pedido llega por parámetro (limites.js).
 * Las usa el formulario (index.html hoy; formulario.js en la migración). */

/* Cantidades: una por línea, como texto (así llega del campo). Las vacías o no numéricas no suman. */
function entero(valor) {
  const n = parseInt(valor, 10);
  return n > 0 ? n : 0;
}

export function totalUnidades(cantidades) {
  return cantidades.reduce((suma, c) => suma + entero(c), 0);
}

export function lineasConCantidad(cantidades) {
  return cantidades.filter((c) => entero(c) > 0).length;
}

/* Texto del total debajo del pedido. Vacío si no hay ninguna cantidad cargada. */
export function textoTotal(cantidades, formatear, minimo) {
  const lineas = lineasConCantidad(cantidades);
  if (!lineas) return { texto: '', bajo: false };
  const total = totalUnidades(cantidades);
  let texto = 'Total: ' + formatear(total) + ' unidades';
  const bajo = total < minimo;
  if (bajo) texto += '. El pedido mínimo es de ' + formatear(minimo) + ' unidades en total.';
  return { texto, bajo };
}

/* El pedido se puede enviar solo si suma al menos el mínimo (regla de MadyPack: no hay excepciones). */
export function alcanzaMinimo(cantidades, minimo) {
  return totalUnidades(cantidades) >= minimo;
}

/* El celular es opcional; si se completa, debe tener al menos 8 dígitos. */
export function celularValido(valor) {
  const texto = String(valor || '').trim();
  if (!texto) return true;
  return texto.replace(/\D/g, '').length >= 8;
}

/* Datos del evento "pedido": nunca incluye datos personales, solo cuántos tipos y cuántas unidades. */
export function resumenPedido(cantidades) {
  return {
    tipos_de_bolsa: cantidades.length,
    unidades: totalUnidades(cantidades),
    content_name: 'Cotización web',
  };
}
