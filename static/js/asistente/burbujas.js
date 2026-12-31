// SPDX-License-Identifier: AGPL-3.0-or-later
/* Contenido de un mensaje del chat: texto, enlaces de WhatsApp y enlace al formulario de la página. */

import { partesDelTexto } from '../medicion/whatsapp-madybot.js';

export const TEXTO_ENLACE_FORMULARIO = 'Cotizá tu pedido';
const ENLACE_FORMULARIO = /https?:\/\/[^\s/?#]+\/#cotizar(?![\w-])/g;

function hostDe(direccion) {
  try {
    return new URL(direccion).host;
  } catch {
    return null;   // mal formada: la puede escribir cualquiera y queda como texto
  }
}

/* Separa del texto los enlaces al formulario de este sitio; los de otro host quedan como texto. */
export function partesConFormulario(texto, host) {
  const partes = [];
  let desde = 0;
  for (const m of texto.matchAll(ENLACE_FORMULARIO)) {
    if (hostDe(m[0]) !== host) continue;
    if (m.index > desde) partes.push({ tipo: 'texto', valor: texto.slice(desde, m.index) });
    partes.push({ tipo: 'formulario', valor: m[0] });
    desde = m.index + m[0].length;
  }
  if (desde < texto.length) partes.push({ tipo: 'texto', valor: texto.slice(desde) });
  return partes;
}

/* Cierra el chat y deja el formulario a la vista. Sin formulario en la página, el enlace navega. */
function enlaceFormulario(doc, href, cerrarChat) {
  const a = doc.createElement('a');
  a.href = href;
  a.textContent = TEXTO_ENLACE_FORMULARIO;
  a.addEventListener('click', (evento) => {
    const formulario = doc.getElementById('cotizar');
    if (!formulario) return;
    evento.preventDefault();
    cerrarChat();
    formulario.setAttribute('tabindex', '-1');   // el foco sigue a quien usa teclado o lector
    formulario.focus({ preventScroll: true });
    formulario.scrollIntoView();
  });
  return a;
}

export function llenarBurbuja(doc, p, texto, { enlaceWhatsapp, cerrarChat, host = globalThis.location?.host }) {
  const partes = partesDelTexto(texto).flatMap((parte) => (
    parte.tipo === 'texto' ? partesConFormulario(parte.valor, host) : [parte]));
  if (partes.every((parte) => parte.tipo === 'texto')) {
    p.textContent = texto;
    return;
  }
  for (const { tipo, valor } of partes) {
    if (tipo === 'texto') p.appendChild(doc.createTextNode(valor));
    else p.appendChild(tipo === 'enlace' ? enlaceWhatsapp(valor) : enlaceFormulario(doc, valor, cerrarChat));
  }
}
