// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador de DOM y estado visual para el formulario de cotización. */

import { textoDelTotal, esTotalBajo } from './formulario.js';
import { construirHtmlFallo } from './validacion.js';

export function crearVistaCotizacion({
  doc = document,
  form,
  area,
  success,
  status,
  submitBtn,
  totalBox,
}) {
  const urlWhatsapp = () => {
    const wa = doc.querySelector('.js-whatsapp');
    return wa ? wa.href : '';
  };

  return {
    mostrarErrorCampo(input, msg) {
      const box = doc.getElementById(`${input.id}-error`);
      if (!box) return;
      box.textContent = msg;
      if (msg) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    },
    limpiarEstado() {
      status.textContent = '';
      status.className = 'mp-form__status';
    },
    mostrarErrorTexto(texto) {
      status.className = 'mp-form__status mp-form__status--error';
      status.textContent = texto;
    },
    mostrarErrorHtml(html) {
      status.className = 'mp-form__status mp-form__status--error';
      const texto = String(html || '');
      const m = /<a\s+href="([^"]+)"([^>]*)>([^<]+)<\/a>/.exec(texto);
      if (!m) {
        status.textContent = texto;
        return;
      }
      const nodos = [doc.createTextNode(texto.slice(0, m.index))];
      const enlace = doc.createElement('a');
      enlace.href = m[1];
      if (m[2].includes('_blank')) {
        enlace.target = '_blank';
        enlace.rel = 'noopener';
      }
      enlace.textContent = m[3];
      nodos.push(enlace, doc.createTextNode(texto.slice(m.index + m[0].length)));
      status.replaceChildren(...nodos);
    },
    actualizarTotal(total, filled, minTotal) {
      if (!filled) {
        totalBox.textContent = '';
        totalBox.className = 'mp-order__total';
        return;
      }
      totalBox.textContent = textoDelTotal(total, minTotal);
      totalBox.className = `mp-order__total${esTotalBajo(total, minTotal) ? ' is-low' : ''}`;
    },
    mostrarExito() {
      area.hidden = true;
      success.hidden = false;
      doc.getElementById('cotizar').scrollIntoView({ block: 'start' });
      doc.getElementById('mp-success-title').focus({ preventScroll: true });
    },
    mostrarFallo(esFiltro) {
      this.mostrarErrorHtml(construirHtmlFallo(esFiltro, urlWhatsapp()));
    },
    fijarEnviando(enviando) {
      if (enviando) {
        submitBtn.setAttribute('aria-busy', 'true');
        submitBtn.disabled = true;
        submitBtn.textContent = 'Enviando…';
      } else {
        submitBtn.removeAttribute('aria-busy');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Enviar para cotizar';
      }
    },
    reiniciar(lineas) {
      form.reset();
      lineas.dejarUna();
      form.querySelectorAll('[aria-invalid]').forEach((i) => this.mostrarErrorCampo(i, ''));
      success.hidden = true;
      area.hidden = false;
      doc.getElementById('mp-nombre').focus();
    },
    urlWhatsapp,
  };
}
