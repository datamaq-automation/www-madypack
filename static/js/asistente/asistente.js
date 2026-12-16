// SPDX-License-Identifier: AGPL-3.0-or-later
/* Asistente «Cotizá online» (SPEC 20, etapa 4). Sin dependencias ni scripts de terceros.
 *
 * - crearConversacion(): lógica pura, sin DOM. Habla con /api/asistente y entrega cada respuesta
 *   como {texto, opciones, estado}. Se prueba con Node.
 * - montar(): el adaptador del DOM. Se activa en modo asistido (ES_WHATSAPP=false).
 *
 * Seguridad: todo lo que se muestra va con textContent, nunca como HTML. Un texto vacío (textos
 * sin aprobar) no muestra burbuja; las opciones del catálogo se muestran igual como botones. */

const BASE = '/api/asistente/conversaciones';

export function crearConversacion(pedir) {
  let id = null;
  function respuesta(cuerpo) {
    if (!cuerpo || cuerpo.ok !== true) return { error: true, texto: '', opciones: [], estado: null };
    id = cuerpo.id;
    const r = cuerpo.respuesta || {};
    return {
      error: false,
      texto: typeof r.texto === 'string' ? r.texto : '',
      opciones: Array.isArray(r.opciones) ? r.opciones.map(String) : [],
      estado: cuerpo.estado
    };
  }
  return {
    async iniciar(token) {
      return respuesta(await pedir(BASE, { token: token || '' }));
    },
    async decir(texto) {
      const limpio = String(texto || '').trim().slice(0, 500);
      if (!limpio || id === null) return { error: true, texto: '', opciones: [], estado: null };
      return respuesta(await pedir(BASE + '/' + encodeURIComponent(id) + '/mensajes', { texto: limpio }));
    },
    async enviarAudio(archivo) {
      if (!archivo || id === null) return { error: true, texto: '', opciones: [], estado: null };
      return respuesta(await pedir(BASE + '/' + encodeURIComponent(id) + '/audio', archivo, 'POST_AUDIO'));
    },
    async mensajesOperador(desde = 0) {
      if (id === null) return { mensajes: [], siguiente: desde };
      const res = await pedir(BASE + '/' + encodeURIComponent(id) + '/mensajes?desde=' + encodeURIComponent(String(desde)), null, 'GET');
      if (!res || res.ok !== true) return { mensajes: [], siguiente: desde };
      return {
        mensajes: Array.isArray(res.mensajes) ? res.mensajes : [],
        siguiente: typeof res.siguiente === 'number' ? res.siguiente : desde
      };
    },
    get id() { return id; }
  };
}

async function pedirJson(url, cuerpo, metodo = 'POST') {
  try {
    const opciones = {
      method: metodo,
      headers: { Accept: 'application/json' },
      credentials: 'same-origin'
    };
    if (metodo === 'POST_AUDIO') {
      opciones.method = 'POST';
      opciones.headers['Content-Type'] = 'audio/wav';
      opciones.body = cuerpo;
    } else if (metodo !== 'GET') {
      opciones.headers['Content-Type'] = 'application/json';
      opciones.body = JSON.stringify(cuerpo);
    }
    const r = await fetch(url, opciones);
    return await r.json();
  } catch {
    return null;
  }
}

export function montar(doc, conversacion) {
  const raiz = doc.getElementById('mp-asistente');
  if (!raiz || raiz.dataset.habilitado !== 'true') return null;
  const abrir = doc.getElementById('mp-asistente-abrir');
  const panel = raiz.querySelector('.mp-asistente__panel');
  const lista = raiz.querySelector('.mp-asistente__mensajes');
  const botones = raiz.querySelector('.mp-asistente__opciones');
  const form = raiz.querySelector('form');
  const campo = form.querySelector('input');
  const audioInput = form.querySelector('.mp-asistente__audio-input');
  const audioBtn = form.querySelector('.mp-asistente__audio-btn');
  abrir.hidden = false;

  // Medición: mpTrack lo publica medicion.js y solo empuja con consentimiento. Sin medición, no hace nada.
  const registrar = (nombre, datos) => {
    if (typeof globalThis.mpTrack === 'function') globalThis.mpTrack(nombre, datos);
  };
  let leadRegistrado = false;     // lead_asistente: una vez por conversación
  let aperturaRegistrada = false; // asistente_abierto: una vez por carga de página
  let origenApertura;             // ubicacion del .js-whatsapp que abrió el panel, si lo hubo
  const ubicacionDe = (el) => {
    if (el.classList && el.classList.contains('mp-wa-float')) return 'flotante';
    const sec = el.closest ? el.closest('section[id], header, aside, footer') : null;
    return sec ? (sec.id || sec.tagName.toLowerCase()) : 'otro';
  };

  function burbuja(texto, clase) {
    if (!texto) return;                       // texto sin aprobar: no hay burbuja
    const p = doc.createElement('p');
    p.className = 'mp-asistente__burbuja ' + clase;
    p.textContent = texto;
    lista.appendChild(p);
  }
  function mostrar(r) {
    botones.replaceChildren();
    if (r.error) return;
    // La cotización queda confirmada cuando el backend llega al estado «cierre». Después sigue
    // devolviendo «cierre» en cada mensaje, por eso se registra una sola vez.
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
    burbuja(texto, 'mp-asistente__burbuja--cliente');
    mostrar(await conversacion.decir(texto));
  }
  // Turnstile: misma clave pública y mismo script que el formulario (formulario-config.js). Sin
  // clave o sin el script, se inicia sin token y decide el backend.
  function conToken(listo) {
    const clave = (globalThis.MP_FORMULARIO || {}).turnstileSitekey || '';
    const caja = raiz.querySelector('.mp-asistente__verificacion');
    if (!/^[0-9]x[A-Za-z0-9_-]{10,}$/.test(clave) || !globalThis.turnstile || !caja) return listo('');
    caja.hidden = false;
    globalThis.turnstile.render(caja, {
      sitekey: clave,
      language: 'es',
      callback: (token) => { caja.hidden = true; listo(token); }
    });
  }
  let iniciada = false;
  let cursorOperador = 0;
  let temporizador = null;
  let socket = null;
  async function consultarOperador() {
    if (typeof conversacion.mensajesOperador !== 'function' || panel.hidden) return;
    const res = await conversacion.mensajesOperador(cursorOperador);
    cursorOperador = res.siguiente;
    for (const msg of res.mensajes) burbuja(msg.texto, 'mp-asistente__burbuja--asistente');
  }
  function iniciarPolling() {
    if (
      temporizador !== null
      || typeof conversacion.mensajesOperador !== 'function'
      || typeof globalThis.setInterval !== 'function'
    ) return;
    temporizador = globalThis.setInterval(consultarOperador, 4000);
    if (temporizador && typeof temporizador.unref === 'function') temporizador.unref();
  }
  async function iniciarTransporte() {
    if (socket !== null || temporizador !== null) return;
    if (typeof globalThis.WebSocket !== 'function' || typeof globalThis.fetch !== 'function') {
      iniciarPolling();
      return;
    }
    let usarWs = false;
    try {
      const cfgResp = await globalThis.fetch('/api/configuracion', { headers: { Accept: 'application/json' } });
      const cfg = await cfgResp.json();
      usarWs = Boolean(cfg.asistente_websocket);
      if (cfg.audio_habilitado && audioBtn && audioInput) audioBtn.hidden = false;
    } catch { /* fallback a polling */ }
    if (!usarWs || !conversacion.id || typeof globalThis.location === 'undefined') {
      iniciarPolling();
      return;
    }
    const proto = globalThis.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const urlWs = proto + '//' + globalThis.location.host + BASE + '/'
      + encodeURIComponent(conversacion.id) + '/ws?desde=' + encodeURIComponent(String(cursorOperador));
    try {
      socket = new globalThis.WebSocket(urlWs);
      socket.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg && msg.texto) {
            cursorOperador += 1;
            burbuja(msg.texto, 'mp-asistente__burbuja--asistente');
          }
        } catch { /* mensaje mal formado ignorado */ }
      };
      socket.onerror = () => { if (socket) socket.close(); };
      socket.onclose = () => { socket = null; iniciarPolling(); };
    } catch {
      socket = null;
      iniciarPolling();
    }
  }
  // En modo asistido (ES_WHATSAPP=false), los disparadores del chat y enlaces de WhatsApp abren el widget propio.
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
      iniciarTransporte();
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
      iniciarTransporte();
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
      if (!archivo) return;
      burbuja('[Audio enviado]', 'mp-asistente__burbuja--usuario');
      mostrar(await conversacion.enviarAudio(archivo));
    });
  }
  return { enviar };
}

if (typeof document !== 'undefined') montar(document, crearConversacion(pedirJson));
