// SPDX-License-Identifier: AGPL-3.0-or-later
/* Formulario de cotización: reglas de validación y textos del pedido (#76, PR 3).
 * Funciones puras: no tocan el DOM ni llaman a medición. Mostrar errores, foco y eventos siguen
 * en index.html hasta el PR 4 (envío). El mínimo llega por parámetro (limites.js). */

import { unidadesDe } from './dominio.js';

export const MENSAJES = {
  nombre: { valueMissing: 'Ingresá tu nombre y apellido.' },
  email: {
    valueMissing: 'Ingresá tu email.',
    typeMismatch: 'Revisá el email: parece incompleto (ej: nombre@empresa.com).',
  },
  cantidad: {
    valueMissing: 'Ingresá la cantidad.',
    rangeUnderflow: 'Ingresá una cantidad mayor a 0.',
    stepMismatch: 'Ingresá un número entero.',
    badInput: 'Ingresá solo números.',
  },
};

/* "lineas[0][cantidad]" → "cantidad"; "nombre" → "nombre". */
export function tipoDeCampo(nombre) {
  const m = nombre.match(/\[(\w+)\]$/);
  return m ? m[1] : nombre;
}

/* La cantidad es un campo de texto: el navegador no valida el número y las reglas van acá. */
function mensajeDeCantidad(valor) {
  const texto = valor.trim();
  const m = MENSAJES.cantidad;
  if (!texto) return m.valueMissing;
  if (!/^-?[\d.,]+$/.test(texto)) return m.badInput;
  const n = unidadesDe(texto);
  if (n === 0 || texto.startsWith('-')) return m.rangeUnderflow;
  return n === null ? m.stepMismatch : '';
}

/* campo: { name, value, validity }. Devuelve el texto del error, o '' si el campo está bien. */
export function mensajeDeCampo(campo) {
  if (tipoDeCampo(campo.name) === 'cantidad') return mensajeDeCantidad(campo.value);
  const v = campo.validity;
  const mensajes = MENSAJES[tipoDeCampo(campo.name)] || {};
  if (campo.name === 'celular' && campo.value.trim() && campo.value.replace(/\D/g, '').length < 8) {
    return 'Revisá el número: debe tener al menos 8 dígitos.';
  }
  if (v.valid) return '';
  for (const clave in mensajes) if (v[clave]) return mensajes[clave];
  return 'Revisá este campo.';
}

/* Entero no negativo con punto de miles, igual que toLocaleString('es-AR'). El primer uso de toLocaleString
 * carga los datos del idioma y demoraba más de 100 ms la primera tecla en «cantidad» (#138). */
export function formatearUnidades(n) {
  return String(n).replace(/\B(?=(\d{3})+$)/g, '.');
}

export function esTotalBajo(total, minimo) {
  return total < minimo;
}

/* Texto de la línea de total, con más de cero unidades cargadas. */
export function textoDelTotal(total, minimo) {
  let txt = 'Total: ' + formatearUnidades(total) + ' unidades';
  if (esTotalBajo(total, minimo)) {
    txt += '. El pedido mínimo es de ' + formatearUnidades(minimo) + ' unidades en total.';
  }
  return txt;
}

/* Mensaje de pedido por debajo del mínimo (HTML: lleva el enlace a WhatsApp, leído del DOM por el llamador). */
export function textoMinimo(total, minimo, enlaceWhatsapp) {
  return (
    'El pedido mínimo es de ' + formatearUnidades(minimo) + ' unidades en total (ahora suma ' +
    formatearUnidades(total) + '). Para pedidos más chicos, escribinos por ' +
    '<a href="' + enlaceWhatsapp + '" target="_blank" rel="noopener">WhatsApp</a>.'
  );
}
