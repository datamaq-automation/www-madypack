// SPDX-License-Identifier: AGPL-3.0-or-later
// static/js/asistente/vista.js
/* Qué se ve del chat: el último mensaje y, con el teclado abierto, el panel entero (celulares). */

const MARGEN_PX = 8;
const TECLADO_PX = 100;   // menos que esto es la barra del navegador, no un teclado

export function vigilarVista({ panel, lista, ventana = globalThis }) {
  let leyendoArriba = false;
  let puesto = null;      // dónde quedó la lista la última vez que se movió desde acá

  /* Muestra el último mensaje; si no entra entero, desde su comienzo. */
  const destino = () => {
    const ultimo = lista.lastElementChild;
    const comienzo = ultimo ? ultimo.offsetTop - lista.offsetTop : NaN;
    return ultimo && ultimo.offsetHeight > lista.clientHeight ? comienzo : lista.scrollHeight;
  };
  function irAlUltimoMensaje() {
    if (typeof lista.scrollTop !== 'number' || typeof lista.scrollHeight !== 'number') return;
    leyendoArriba = false;
    lista.scrollTop = destino();
    puesto = lista.scrollTop;
  }
  lista.addEventListener?.('scroll', () => {
    if (puesto !== null && Math.abs(lista.scrollTop - puesto) <= 1) return;
    const hasta = Math.min(destino(), lista.scrollHeight - lista.clientHeight);
    leyendoArriba = lista.scrollTop < hasta - MARGEN_PX;
  });
  /* El área cambia de alto (teclado, giro, opciones): se vuelve al último, salvo que esté leyendo. */
  if (typeof ventana.ResizeObserver === 'function') {
    new ventana.ResizeObserver(() => { if (!leyendoArriba) irAlUltimoMensaje(); }).observe(lista);
  }

  /* Hay teclados que tapan la página sin cambiar su alto: el panel se ajusta a lo que queda visible. */
  const vista = ventana.visualViewport;
  function acomodar() {
    const tapa = vista.scale <= 1.05 && ventana.innerHeight - vista.height > TECLADO_PX;
    const abajo = Math.max(0, ventana.innerHeight - vista.height - vista.offsetTop);
    Object.assign(panel.style, tapa
      ? { top: 'auto', bottom: `${abajo + 8}px`, height: `${Math.min(560, vista.height - 16)}px`, zIndex: '61' }
      : { top: '', bottom: '', height: '', zIndex: '' });
    /* Con poco alto, los mensajes ceden lugar para que el campo y «Enviar» no queden cortados. */
    if (lista.style) lista.style.minHeight = tapa ? '64px' : '';
  }
  if (vista && panel.style) {
    vista.addEventListener('resize', acomodar);
    vista.addEventListener('scroll', acomodar);
  }

  return { irAlUltimoMensaje };
}
