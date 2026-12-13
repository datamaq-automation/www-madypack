// SPDX-License-Identifier: AGPL-3.0-or-later
/* Líneas del pedido: una por cada tipo de bolsa. Agregar, quitar, renumerar y leer las cantidades.
 * El DOM llega por parámetro: este módulo no busca nada en el documento. Las reglas del pedido
 * (total, mínimo, máximo) siguen en dominio.js. */

import { MAX_LINEAS } from './dominio.js';

export const CAMPOS = ['papel', 'manija', 'medida', 'logo', 'cantidad'];

/* lista: contenedor de las líneas. botonAgregar: "Agregar otro tipo de bolsa". molde: una línea
 * limpia (se clona al crear, antes de cualquier cambio). alRenumerar: se llama después de cada cambio. */
export function crearLineas({ lista, botonAgregar, molde, alRenumerar = () => {} }) {
  const plantilla = molde.cloneNode(true);

  function todas() {
    return Array.from(lista.querySelectorAll('.mp-line'));
  }

  function campo(linea, nombre) {
    return linea.querySelector(`[name$="[${nombre}]"]`);
  }

  function cantidad(linea) {
    return linea.querySelector('input[type="number"]');
  }

  /* Renumera títulos, names, ids y etiquetas. Sin esto, los names bolsas[i] quedan desalineados. */
  function renumerar() {
    const todasLas = todas();
    todasLas.forEach((linea, i) => {
      linea.querySelector('.mp-line__title').textContent = 'Bolsa ' + (i + 1);
      CAMPOS.forEach((f) => {
        const el = campo(linea, f);
        el.name = `bolsas[${i}][${f}]`;
        el.id = `mp-l${i}-${f}`;
        el.previousElementSibling.htmlFor = el.id;
      });
      const q = cantidad(linea);
      const err = linea.querySelector('.mp-field__error');
      err.id = q.id + '-error';
      q.setAttribute('aria-describedby', err.id);
      const rm = linea.querySelector('.mp-line__remove');
      rm.hidden = todasLas.length === 1;
      rm.querySelector('.mp-sr-only').textContent = 'bolsa ' + (i + 1);
    });
    botonAgregar.hidden = todasLas.length >= MAX_LINEAS;
    alRenumerar();
  }

  /* Agrega una línea limpia al final. Devuelve la línea nueva, o null si ya está en el máximo. */
  function agregar() {
    if (todas().length >= MAX_LINEAS) return null;
    const linea = plantilla.cloneNode(true);
    lista.appendChild(linea);
    renumerar();
    return linea;
  }

  function vacia(linea) {
    return CAMPOS.every((f) => !campo(linea, f).value);
  }

  /* Quita una línea y devuelve la que queda en su lugar, para llevar el foco ahí. */
  function quitar(linea) {
    const i = todas().indexOf(linea);
    linea.remove();
    renumerar();
    const resto = todas();
    return resto[Math.min(i, resto.length - 1)];
  }

  /* Descarta las líneas totalmente vacías, si hay más de una. */
  function descartarVacias() {
    todas().forEach((linea) => {
      if (vacia(linea) && todas().length > 1) linea.remove();
    });
    renumerar();
  }

  /* Deja una sola línea (al reiniciar el formulario). */
  function dejarUna() {
    todas().slice(1).forEach((linea) => linea.remove());
    renumerar();
  }

  return { todas, campo, cantidad, agregar, vacia, quitar, descartarVacias, dejarUna, renumerar };
}
