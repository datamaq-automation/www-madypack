// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador DOM del asistente «Cotizá online» (SPEC 20). Sin dependencias de terceros. */

import { crearGrabador } from './audio.js';
import { llenarBurbuja } from './burbujas.js';
import { conReintento, crearConversacion, pedirJson } from './cliente.js';
import { atribucionDesdeUrl, mostrarAviso, renderizarFormularioContacto } from './contacto.js';
import { crearTransporte } from './transporte.js';
import { crearVerificacion } from './verificacion.js';
import { renderizarVistaPreviaLogo } from './vista_previa_logo.js';
import { crearReportador, enviarReporteEnRed, versionDelScript } from './reporte.js';
import { esEnlaceDeMadybot, eventosDePasos, nuevoIdDeMedicion, EVENTO_WHATSAPP_MADYBOT, motivoDelEnlace, TEXTO_ENLACE_WHATSAPP } from '../medicion/whatsapp-madybot.js';

export { crearConversacion };

/* Cuánto esperar antes de mostrar «Conectando…»: si conecta enseguida, no parpadea. */
const AVISO_MS = 300;

export function montar(doc, conversacion, { avisoMs = AVISO_MS, ...topes } = {}) {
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
  const medidos = new Set();
  const idMedicion = nuevoIdDeMedicion();
  let vistaLogoHabilitada = false;
  let conLogoSeleccionado = false;
  let aperturaRegistrada = false;
  let origenApertura;
  const ubicacionDe = (el) => {
    if (el.classList && el.classList.contains('mp-wa-float')) return 'flotante';
    const sec = el.closest ? el.closest('section[id], header, aside, footer') : null;
    return sec ? (sec.id || sec.tagName.toLowerCase()) : 'otro';
  };

  /* Muestra el último mensaje; si no entra entero, desde su comienzo. */
  function irAlUltimoMensaje() {
    if (typeof lista.scrollTop !== 'number' || typeof lista.scrollHeight !== 'number') return;
    const ultimo = lista.lastElementChild;
    const comienzo = ultimo ? ultimo.offsetTop - lista.offsetTop : NaN;
    lista.scrollTop = ultimo && ultimo.offsetHeight > lista.clientHeight ? comienzo : lista.scrollHeight;
  }
  /* Al deshabilitar o quitar el control con foco, el foco cae en <body>: se pierde el lugar y Escape deja
   * de cerrar el panel. Solo se recupera si se perdió, sin sacarlo de donde lo haya puesto la persona. */
  function recuperarFoco(destino) {
    const activo = doc.activeElement;
    if (!panel.hidden && (!activo || activo === doc.body)) destino.focus();
  }

  function burbuja(texto, clase) {
    if (!texto) return null;
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja ' + clase;
    llenarBurbuja(doc, p, texto, { enlaceWhatsapp, cerrarChat: () => cerrarPanel() });
    lista.appendChild(p);
    irAlUltimoMensaje();
    return p;
  }
  /* Enlace de WhatsApp de ventas dentro del chat. Solo el de MadyBot se mide (T7). */
  function enlaceWhatsapp(href) {
    const a = doc.createElement('a');
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.textContent = TEXTO_ENLACE_WHATSAPP;
    if (esEnlaceDeMadybot(href)) {
      a.addEventListener('click', () => registrar(EVENTO_WHATSAPP_MADYBOT, { motivo: motivoDelEnlace(href) }));
    }
    return a;
  }
  function burbujaVistaPrevia(resultado) {
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja mp-asistente__burbuja--asistente';
    const img = doc.createElement('img');
    img.className = 'mp-asistente__logo-img';
    img.src = resultado.url;
    img.alt = 'Vista previa flexográfica (' + resultado.colores + ' color/es, ' + resultado.lpi + ' LPI, cobertura ' + resultado.cobertura + '%)';
    p.appendChild(img);
    lista.appendChild(p);
    irAlUltimoMensaje();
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
    irAlUltimoMensaje();
  }
  let enviando = false;
  function fijarOcupado(estado) {
    enviando = estado;   // el campo no se deshabilita: perdería el foco, y se puede ir escribiendo
    if (submitBtn) submitBtn.disabled = estado;
    if (audioBtn) audioBtn.disabled = estado;
    if (micBtn) micBtn.disabled = estado;
  }
  /* Enter durante un envío: el texto queda en el campo y sale al terminar, si no se tocó. Se toma la
   * tecla porque con el botón deshabilitado el navegador no dispara «submit». */
  let enEspera = null;
  campo.addEventListener('keydown', (evento) => {
    if (evento.key !== 'Enter' || evento.isComposing || !enviando) return;
    evento.preventDefault();
    enEspera = campo.value;
  });
  function enviarEnEspera(salioBien) {
    const texto = enEspera;
    enEspera = null;
    if (!salioBien || !texto?.trim() || campo.value !== texto) return;
    campo.value = '';
    enviar(texto);
  }
  function mostrar(r) {
    dibujarRespuesta(r);
    /* Las opciones achican el área de mensajes: se baja de nuevo para que la pregunta quede a la vista. */
    irAlUltimoMensaje();
  }
  function dibujarRespuesta(r) {
    botones.replaceChildren();
    if (!r || r.error) {
      burbuja('No pudimos procesar tu consulta. Probá de nuevo en un momento.', 'mp-asistente__burbuja--asistente');
      return;
    }
    if (r.estado === 'cierre' && !leadRegistrado && conversacion.id) {
      leadRegistrado = true;
      registrar('lead_asistente', { transaction_id: idMedicion, form_name: 'asistente' });
    }
    burbuja(r.texto, 'mp-asistente__burbuja--asistente');
    if (r.estado === 'contacto' && typeof conversacion.enviarContacto === 'function') {
      renderizarFormularioContacto(doc, botones, async (datos) => {
        const res = await conversacion.enviarContacto({
          ...atribucionDesdeUrl(globalThis.location),
          ...datos,
        });
        if (res && !res.error) {
          mostrar(res);
          recuperarFoco(lista);
        }
        return res;
      });
      return;
    }
    for (const opcion of r.opciones) {
      const b = doc.createElement('button');
      b.type = 'button';
      b.className = 'mp-btn mp-btn--secondary';
      b.textContent = opcion;
      b.addEventListener('click', () => {
        if (opcion === 'Con logo') conLogoSeleccionado = true;
        enviar(opcion);
      });
      botones.appendChild(b);
    }
    if (vistaLogoHabilitada && (conLogoSeleccionado || r.clave === 'aclarar_colores')) {
      renderizarVistaPreviaLogo(doc, botones, { alResultado: burbujaVistaPrevia });
    }
  }
  const reportar = crearReportador({ enviar: enviarReporteEnRed, version: versionDelScript(import.meta.url) });
  /* Apertura del chat (token de Turnstile + creación de la sesión). Un mensaje espera a que termine.
     Si falla, no queda marcada: volver a abrir el chat o mandar un mensaje la intenta de nuevo (#507). */
  const pedirToken = crearVerificacion({ doc, caja: raiz.querySelector('.mp-asistente__verificacion'), ...topes });
  let conectada = false;
  let sesionEnCurso = null;
  async function conectar() {
    const r = await conversacion.iniciar(await pedirToken());
    if (!r || r.error) return;
    conectada = true;
    mostrar(r);
    transporte.iniciar();
  }
  /* Una sola apertura a la vez. Avisa mientras espera y, si falla, una sola vez. */
  async function intentarConectar() {
    let aviso = null;
    const reloj = setTimeout(() => {
      aviso = burbuja('Conectando…', 'mp-asistente__burbuja--asistente');
    }, avisoMs);
    try {
      await conectar();
    } catch { /* se informa abajo */ } finally {
      clearTimeout(reloj);
      if (aviso) aviso.remove();
    }
    if (!conectada) {
      botones.replaceChildren();
      burbuja('No pudimos conectar con el chat en este momento.', 'mp-asistente__burbuja--asistente');
    }
    return conectada;
  }
  function abrirSesion() {
    sesionEnCurso ??= intentarConectar().finally(() => { sesionEnCurso = null; });
    return sesionEnCurso;
  }
  /* No se envió: lo escrito vuelve al campo y sale de la lista, así al reenviar no se ve dos veces.
   * Si ya hay otro texto en el campo, el mensaje queda en la lista para no perderlo. */
  function devolverAlCampo(texto, enviada) {
    if (campo.value) return;
    campo.value = texto;
    enviada?.remove();
  }
  const reabrirSesion = () => { conectada = false; return abrirSesion(); };
  async function enviar(texto) {
    if (enviando) return;
    /* Quien escribe sigue en el campo; quien tocó una opción va a los mensajes (sin abrir el teclado). */
    const destino = botones.contains && botones.contains(doc.activeElement) ? lista : campo;
    if (submitBtn && doc.activeElement === submitBtn) campo.focus();
    fijarOcupado(true);
    let salioBien = false;
    try {
      const enviada = burbuja(texto, 'mp-asistente__burbuja--cliente');
      if (!conectada && !(await abrirSesion())) {
        reportar('envio_fallido');
        devolverAlCampo(texto, enviada);
        return;
      }
      let respuesta;
      try {
        respuesta = await conReintento(() => conversacion.decir(texto), reabrirSesion);
      } catch {
        /* No se relanza: quien llama no espera la promesa. mostrar() avisa del error en el chat. */
        respuesta = { error: true };
      }
      if (respuesta.error) { reportar('envio_fallido'); devolverAlCampo(texto, enviada); }
      mostrar(respuesta);
      salioBien = !respuesta.error;
    } finally {
      fijarOcupado(false);
      recuperarFoco(destino);
      enviarEnEspera(salioBien);
    }
  }
  const transporte = crearTransporte({
    conversacion,
    estaOculto: () => Boolean(panel.hidden),
    alMensaje: (texto, pasos) => {
      burbuja(texto, 'mp-asistente__burbuja--asistente');
      for (const evento of eventosDePasos(pasos, medidos)) {
        registrar(evento, { transaction_id: idMedicion, form_name: 'asistente' });
      }
    },
    alError: reportar,
    alAudioHabilitado: () => {
      if (audioBtn && audioInput) audioBtn.hidden = false;
      if (micBtn && grabador.soportado()) micBtn.hidden = false;
    },
    alVistaPreviaLogoHabilitada: () => { vistaLogoHabilitada = true; },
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
  let cancelarGrabacion = () => {};
  const cerrarPanel = () => {
    cancelarGrabacion();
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
  abrir.addEventListener('click', () => {
    const abrirPanel = panel.hidden !== false;
    panel.hidden = !abrirPanel;
    abrir.setAttribute('aria-expanded', String(abrirPanel));
    if (!abrirPanel) return;
    if (!aperturaRegistrada) {
      aperturaRegistrada = true;
      mostrarAviso(doc, panel, lista, campo);
      registrar('asistente_abierto', origenApertura ? { ubicacion: origenApertura } : {});
    }
    origenApertura = undefined;
    campo.focus();
    if (conectada) {
      transporte.iniciar();
      return;
    }
    abrirSesion();
  });
  form.addEventListener('submit', (evento) => {
    evento.preventDefault();
    if (enviando) return;
    const texto = campo.value;
    campo.value = '';
    if (texto.trim()) enviar(texto);
  });
  async function enviarClip(archivo) {
    if (!archivo || enviando) return;
    fijarOcupado(true);
    let salioBien = false;
    try {
      burbujaAudio(archivo);
      const respuesta = await conReintento(() => conversacion.enviarAudio(archivo), reabrirSesion);
      mostrar(respuesta);
      salioBien = !respuesta?.error;
    } finally {
      fijarOcupado(false);
      recuperarFoco(micBtn && !micBtn.hidden ? micBtn : lista);
      enviarEnEspera(salioBien);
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
    // Micrófono estilo WhatsApp (#350, tarea 4): mantener apretado para grabar, soltar para enviar.
    // Soltar fuera del botón cancela. Por teclado, Enter/Espacio alterna: empieza y después envía.
    // Escape cancela (vía cerrarPanel). Con pointer, el clic que sigue al pointerup se ignora.
    const tiempo = micBtn.querySelector ? micBtn.querySelector('.mp-asistente__mic-tiempo') : null;
    let temporizador = null;
    let inicioGrabacion = 0;
    let puntero = null;
    let pendiente = Promise.resolve();
    const formatearTiempo = (ms) => {
      const s = Math.floor(ms / 1000);
      return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    };
    const pintar = (grabando) => {
      micBtn.setAttribute('aria-pressed', String(grabando));
      micBtn.setAttribute('aria-label', grabando
        ? 'Grabando. Soltá para enviar, o arrastrá afuera o presioná Escape para cancelar'
        : 'Grabar mensaje de voz: mantené apretado para grabar y soltá para enviar');
      if (micBtn.classList) micBtn.classList[grabando ? 'add' : 'remove']('is-recording');
      if (tiempo) tiempo.textContent = grabando ? '0:00' : '';
    };
    async function empezar() {
      if (grabador.grabando) return;
      try {
        await grabador.iniciar();
      } catch {
        burbuja('No pudimos acceder al micrófono. Verificá los permisos del navegador.', 'mp-asistente__burbuja--asistente');
        return;
      }
      inicioGrabacion = Date.now();
      pintar(true);
      temporizador = setInterval(() => {
        if (tiempo) tiempo.textContent = formatearTiempo(Date.now() - inicioGrabacion);
      }, 500);
    }
    async function terminar(conEnvio) {
      if (!grabador.grabando) return;
      clearInterval(temporizador);
      temporizador = null;
      pintar(false);
      const clip = await grabador.detener();
      if (conEnvio) await enviarClip(clip);
    }
    cancelarGrabacion = () => { pendiente.then(() => terminar(false)); };

    micBtn.addEventListener('pointerdown', (evento) => {
      if (evento.button !== undefined && evento.button !== 0) return;
      puntero = evento.pointerId;
      try {
        if (micBtn.setPointerCapture) micBtn.setPointerCapture(evento.pointerId);
      } catch { /* sin captura: el soltar se toma igual */ }
      pendiente = empezar();
    });
    const soltar = (evento, enviar) => {
      if (puntero === null) return;
      puntero = null;
      const r = micBtn.getBoundingClientRect ? micBtn.getBoundingClientRect() : null;
      const adentro = !r || (evento.clientX >= r.left && evento.clientX <= r.right
        && evento.clientY >= r.top && evento.clientY <= r.bottom);
      pendiente.then(() => terminar(enviar && adentro));
    };
    micBtn.addEventListener('pointerup', (evento) => soltar(evento, true));
    micBtn.addEventListener('pointercancel', (evento) => soltar(evento, false));
    micBtn.addEventListener('contextmenu', (evento) => evento.preventDefault());
    micBtn.addEventListener('click', (evento) => {
      // detail 0 = activado por teclado; los clics de puntero ya los resolvió pointerdown/pointerup.
      if (evento.detail !== 0) return;
      if (grabador.grabando) terminar(true);
      else empezar();
    });
    pintar(false);
  }
  return { enviar };
}

if (typeof document !== 'undefined') montar(document, crearConversacion(pedirJson));
