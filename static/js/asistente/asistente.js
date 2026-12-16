// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador DOM del asistente «Cotizá online» (SPEC 20). Sin dependencias de terceros. */

import { esClaveTurnstileValida } from '../cotizacion/validacion.js';
import { crearConversacion, pedirJson } from './cliente.js';
import { crearTransporte } from './transporte.js';

export { crearConversacion };

export function montar(doc, conversacion) {
  const raiz = doc.getElementById('mp-asistente');
  if (!raiz || raiz.dataset.habilitado !== 'true') return null;
  const abrir = doc.getElementById('mp-asistente-abrir');
  const panel = raiz.querySelector('.mp-asistente__panel');
  const lista = raiz.querySelector('.mp-asistente__mensajes');
  const botones = raiz.querySelector('.mp-asistente__opciones');
  const form = raiz.querySelector('form');
  const campo = form.querySelector('input');
  const submitBtn = form.querySelector('button[type="submit"]');
  const audioInput = form.querySelector('.mp-asistente__audio-input');
  const audioBtn = form.querySelector('.mp-asistente__audio-btn');
  abrir.hidden = false;

  const registrar = (nombre, datos) => {
    if (typeof globalThis.mpTrack === 'function') globalThis.mpTrack(nombre, datos);
  };
  let leadRegistrado = false;
  let aperturaRegistrada = false;
  let origenApertura;
  const ubicacionDe = (el) => {
    if (el.classList && el.classList.contains('mp-wa-float')) return 'flotante';
    const sec = el.closest ? el.closest('section[id], header, aside, footer') : null;
    return sec ? (sec.id || sec.tagName.toLowerCase()) : 'otro';
  };

  function burbuja(texto, clase) {
    if (!texto) return;
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja ' + clase;
    p.textContent = texto;
    lista.appendChild(p);
    if (typeof lista.scrollTop === 'number' && typeof lista.scrollHeight === 'number') {
      lista.scrollTop = lista.scrollHeight;
    }
  }
  let enviando = false;
  function fijarOcupado(estado) {
    enviando = estado;
    campo.disabled = estado;
    if (submitBtn) submitBtn.disabled = estado;
    if (audioBtn) audioBtn.disabled = estado;
  }
  function mostrar(r) {
    botones.replaceChildren();
    if (!r || r.error) {
      burbuja('No pudimos procesar tu consulta. Probá de nuevo en un momento.', 'mp-asistente__burbuja--asistente');
      return;
    }
    if (r.estado === 'cierre' && !leadRegistrado && conversacion.id) {
      leadRegistrado = true;
      registrar('lead_asistente', { transaction_id: String(conversacion.id), form_name: 'asistente' });
    }
    burbuja(r.texto, 'mp-asistente__burbuja--asistente');
    for (const opcion of r.opciones) {
      const b = doc.createElement('button');
      b.type = 'button';
      b.className = 'mp-btn mp-btn--secondary';
      b.textContent = opcion;
      b.addEventListener('click', () => enviar(opcion));
      botones.appendChild(b);
    }
  }
  async function enviar(texto) {
    if (enviando) return;
    fijarOcupado(true);
    try {
      burbuja(texto, 'mp-asistente__burbuja--cliente');
      mostrar(await conversacion.decir(texto));
    } finally {
      fijarOcupado(false);
    }
  }
  function conToken(listo) {
    const clave = (globalThis.MP_FORMULARIO || {}).turnstileSitekey || '';
    const caja = raiz.querySelector('.mp-asistente__verificacion');
    if (!esClaveTurnstileValida(clave) || !globalThis.turnstile || !caja) return listo('');
    caja.hidden = false;
    globalThis.turnstile.render(caja, {
      sitekey: clave,
      language: 'es',
      callback: (token) => { caja.hidden = true; listo(token); },
    });
  }
  const transporte = crearTransporte({
    conversacion,
    estaOculto: () => Boolean(panel.hidden),
    alMensaje: (texto) => burbuja(texto, 'mp-asistente__burbuja--asistente'),
    alAudioHabilitado: () => { if (audioBtn && audioInput) audioBtn.hidden = false; },
  });

  const conectarApertura = (el, ubicacion) => {
    el.addEventListener('click', (evento) => {
      evento.preventDefault();
      if (panel.hidden !== false) {
        origenApertura = ubicacion;
        abrir.click();
      }
    });
  };
  doc.querySelectorAll('[data-abre-asistente]').forEach((el) => conectarApertura(el, undefined));
  doc.querySelectorAll('.js-whatsapp').forEach((el) => conectarApertura(el, ubicacionDe(el)));
  const cerrar = raiz.querySelector('.mp-asistente__cerrar');
  if (cerrar) {
    cerrar.addEventListener('click', () => {
      panel.hidden = true;
      abrir.setAttribute('aria-expanded', 'false');
    });
  }
  let iniciada = false;
  abrir.addEventListener('click', () => {
    const abrirPanel = panel.hidden !== false;
    panel.hidden = !abrirPanel;
    abrir.setAttribute('aria-expanded', String(abrirPanel));
    if (!abrirPanel) return;
    if (!aperturaRegistrada) {
      aperturaRegistrada = true;
      registrar('asistente_abierto', origenApertura ? { ubicacion: origenApertura } : {});
    }
    origenApertura = undefined;
    campo.focus();
    if (iniciada) {
      transporte.iniciar();
      return;
    }
    iniciada = true;
    conToken(async (token) => {
      const r = await conversacion.iniciar(token);
      if (r && r.error) {
        botones.replaceChildren();
        burbuja('No pudimos conectar con el chat en este momento.', 'mp-asistente__burbuja--asistente');
        return;
      }
      mostrar(r);
      transporte.iniciar();
    });
  });
  form.addEventListener('submit', (evento) => {
    evento.preventDefault();
    const texto = campo.value;
    campo.value = '';
    if (texto.trim()) enviar(texto);
  });
  if (audioBtn && audioInput && typeof conversacion.enviarAudio === 'function') {
    audioBtn.addEventListener('click', () => audioInput.click());
    audioInput.addEventListener('change', async () => {
      const archivo = audioInput.files && audioInput.files[0];
      audioInput.value = '';
      if (!archivo || enviando) return;
      fijarOcupado(true);
      try {
        burbuja('[Audio enviado]', 'mp-asistente__burbuja--usuario');
        mostrar(await conversacion.enviarAudio(archivo));
      } finally {
        fijarOcupado(false);
      }
    });
  }
  return { enviar };
}

if (typeof document !== 'undefined') montar(document, crearConversacion(pedirJson));
