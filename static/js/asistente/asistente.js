// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador DOM del asistente «Cotizá online» (SPEC 20). Sin dependencias de terceros. */

import { esClaveTurnstileValida } from '../cotizacion/validacion.js';
import { crearGrabador } from './audio.js';
import { crearConversacion, pedirJson } from './cliente.js';
import { atribucionDesdeUrl, renderizarFormularioContacto } from './contacto.js';
import { crearTransporte } from './transporte.js';
import { renderizarVistaPreviaLogo } from './vista_previa_logo.js';
import { crearReportador, enviarReporteEnRed, versionDelScript } from './reporte.js';
import { esEnlaceDeMadybot, EVENTO_WHATSAPP_MADYBOT, motivoDelEnlace, partesDelTexto, TEXTO_ENLACE_WHATSAPP } from '../medicion/whatsapp-madybot.js';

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
    if (!texto) return;
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja ' + clase;
    const partes = partesDelTexto(texto);
    if (partes.some((parte) => parte.tipo === 'enlace')) {
      for (const parte of partes) {
        p.appendChild(parte.tipo === 'texto' ? doc.createTextNode(parte.valor) : enlaceWhatsapp(parte.valor));
      }
    } else {
      p.textContent = texto;
    }
    lista.appendChild(p);
    irAlUltimoMensaje();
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
    enviando = estado;
    campo.disabled = estado;
    if (submitBtn) submitBtn.disabled = estado;
    if (audioBtn) audioBtn.disabled = estado;
    if (micBtn) micBtn.disabled = estado;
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
      registrar('lead_asistente', { transaction_id: String(conversacion.id), form_name: 'asistente' });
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
  // Apertura del chat (token de Turnstile + creación de la sesión). Un mensaje espera a que termine.
  let sesionEnCurso = null;
  async function enviar(texto) {
    if (enviando) return;
    /* Quien escribe sigue en el campo; quien tocó una opción va a los mensajes (sin abrir el teclado). */
    const destino = botones.contains && botones.contains(doc.activeElement) ? lista : campo;
    fijarOcupado(true);
    try {
      burbuja(texto, 'mp-asistente__burbuja--cliente');
      let respuesta;
      try {
        if (sesionEnCurso) await sesionEnCurso;
        respuesta = await conversacion.decir(texto);
      } catch {
        /* No se relanza: quien llama no espera la promesa. mostrar() avisa del error en el chat. */
        respuesta = { error: true };
      }
      if (respuesta.error) reportar('envio_fallido');
      mostrar(respuesta);
    } finally {
      fijarOcupado(false);
      recuperarFoco(destino);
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
    sesionEnCurso = new Promise((terminar) => {
      conToken(async (token) => {
        try {
          const r = await conversacion.iniciar(token);
          if (r && r.error) {
            botones.replaceChildren();
            burbuja('No pudimos conectar con el chat en este momento.', 'mp-asistente__burbuja--asistente');
            return;
          }
          mostrar(r);
          transporte.iniciar();
        } finally {
          terminar();
        }
      });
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
      recuperarFoco(micBtn && !micBtn.hidden ? micBtn : lista);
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
