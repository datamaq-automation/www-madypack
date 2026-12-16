// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador DOM del asistente «Cotizá online» (SPEC 20). Sin dependencias de terceros. */

import { esClaveTurnstileValida } from '../cotizacion/validacion.js';
import { crearGrabador } from './audio.js';
import { crearConversacion, pedirJson } from './cliente.js';
import { atribucionDesdeUrl, renderizarFormularioContacto } from './contacto.js';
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
  const micBtn = form.querySelector('.mp-asistente__mic-btn');
  const grabador = crearGrabador();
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
  function burbujaAudio(archivo) {
    if (typeof globalThis.URL === 'undefined' || typeof globalThis.URL.createObjectURL !== 'function') {
      burbuja('[Audio enviado]', 'mp-asistente__burbuja--cliente');
      return;
    }
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja mp-asistente__burbuja--cliente';
    const player = doc.createElement('audio');
    player.controls = true;
    player.className = 'mp-asistente__audio-player';
    player.src = globalThis.URL.createObjectURL(archivo);
    p.appendChild(player);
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
    if (micBtn) micBtn.disabled = estado;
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
    if (r.estado === 'contacto' && typeof conversacion.enviarContacto === 'function') {
      renderizarFormularioContacto(doc, botones, async (datos) => {
        const res = await conversacion.enviarContacto({
          ...atribucionDesdeUrl(globalThis.location),
          ...datos,
        });
        if (res && !res.error) mostrar(res);
        return res;
      });
      return;
    }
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
    alAudioHabilitado: () => {
      if (audioBtn && audioInput) audioBtn.hidden = false;
      if (micBtn && grabador.soportado()) micBtn.hidden = false;
    },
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
  // Cerrar (botón o Escape) oculta el panel y devuelve el foco al botón que lo abre (WCAG 2.1.1, 2.4.3).
  const cerrarPanel = () => {
    panel.hidden = true;
    abrir.setAttribute('aria-expanded', 'false');
    abrir.focus();
  };
  const cerrar = raiz.querySelector('.mp-asistente__cerrar');
  if (cerrar) cerrar.addEventListener('click', cerrarPanel);
  panel.addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape' || evento.key === 'Esc') {
      evento.preventDefault();
      cerrarPanel();
    }
  });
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
  async function enviarClip(archivo) {
    if (!archivo || enviando) return;
    fijarOcupado(true);
    try {
      burbujaAudio(archivo);
      mostrar(await conversacion.enviarAudio(archivo));
    } finally {
      fijarOcupado(false);
    }
  }
  if (audioBtn && audioInput && typeof conversacion.enviarAudio === 'function') {
    audioBtn.addEventListener('click', () => audioInput.click());
    audioInput.addEventListener('change', async () => {
      const archivo = audioInput.files && audioInput.files[0];
      audioInput.value = '';
      await enviarClip(archivo);
    });
  }
  if (micBtn && typeof conversacion.enviarAudio === 'function') {
    micBtn.addEventListener('click', async () => {
      if (!grabador.grabando) {
        try {
          await grabador.iniciar();
          micBtn.textContent = 'Detener';
          micBtn.setAttribute('aria-pressed', 'true');
          if (micBtn.classList) micBtn.classList.add('is-recording');
        } catch {
          burbuja('No pudimos acceder al micrófono. Verificá los permisos o adjuntá un .wav.', 'mp-asistente__burbuja--asistente');
        }
        return;
      }
      micBtn.textContent = 'Grabar';
      micBtn.setAttribute('aria-pressed', 'false');
      if (micBtn.classList) micBtn.classList.remove('is-recording');
      await enviarClip(await grabador.detener());
    });
  }
  return { enviar };
}

if (typeof document !== 'undefined') montar(document, crearConversacion(pedirJson));
