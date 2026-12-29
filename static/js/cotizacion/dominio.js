// SPDX-License-Identifier: AGPL-3.0-or-later
/* Reglas del pedido de cotización. Funciones puras: sin DOM, sin red, sin medición. El mínimo del pedido llega por parámetro (limites.js).
 * Las usa el formulario (index.html hoy; formulario.js en la migración). */

/* Unidades de una cantidad escrita: "1500" o con punto de miles, "1.500". Devuelve null si no es un entero o si
 * es ambigua ("1.5", "1,500"): no se adivina. El campo es de texto porque con type="number" el navegador
 * interpreta el punto y descarta la coma antes de que se pueda leer (#524). */
export function unidadesDe(texto) {
  const t = String(texto ?? '').trim();
  if (!/^(\d+|[1-9]\d{0,2}(\.\d{3})+)$/.test(t)) return null;
  return Number(t.replaceAll('.', ''));
}

/* Cantidades: una por línea, como texto (así llega del campo). Las vacías o no válidas no suman. */
function entero(valor) {
  return unidadesDe(valor) ?? 0;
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
