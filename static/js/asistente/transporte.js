// SPDX-License-Identifier: AGPL-3.0-or-later
/* Transporte de mensajes del operador (WebSocket con fallback a polling HTTP). */

import { BASE_ASISTENTE } from './cliente.js';

export function crearTransporte({
  conversacion,
  estaOculto,
  alMensaje,
  alAudioHabilitado,
  alVistaPreviaLogoHabilitada = () => {},
  alError = () => {},
}) {
  let cursorOperador = 0;
  let delCursor = null;   // conversación a la que pertenece el cursor
  let temporizador = null;
  let socket = null;
  let vencida = null;     // conversación que el servidor dio por terminada: no se la sigue

  async function consultarOperador() {
    if (typeof conversacion.mensajesOperador !== 'function' || estaOculto()) return;
    const consultada = conversacion.id;
    const res = await conversacion.mensajesOperador(cursorOperador);
    if (res.inexistente) {
      if (consultada === conversacion.id) terminar();
      return;
    }
    cursorOperador = res.siguiente;
    for (const m of res.mensajes) alMensaje(m.texto, m.pasos);
  }

  function iniciarPolling() {
    if (temporizador !== null) return;
    temporizador = setInterval(consultarOperador, 4000);
    if (temporizador && typeof temporizador.unref === 'function') temporizador.unref();
  }

  function dejarDeConsultar() {
    if (temporizador !== null) { clearInterval(temporizador); temporizador = null; }
  }

  function terminar() {
    vencida = delCursor;
    dejarDeConsultar();
  }

  /* Otra conversación: se suelta lo de la anterior y se cuenta desde cero. */
  function soltarLaAnterior() {
    if (delCursor !== null && delCursor !== conversacion.id) {
      if (socket) { socket.onclose = null; socket.close(); socket = null; }
      dejarDeConsultar();
      cursorOperador = 0;
    }
    delCursor = conversacion.id ?? null;
  }

  async function iniciar() {
    soltarLaAnterior();
    if (socket !== null || temporizador !== null) return;
    if (vencida !== null && vencida === delCursor) return;
    let chatwootActivo = false;
    if (typeof globalThis.fetch === 'function') {
      try {
        const cfgResp = await globalThis.fetch('/api/configuracion', { headers: { Accept: 'application/json' } });
        const cfg = await cfgResp.json();
        chatwootActivo = Boolean(cfg.chatwoot_activo);
        if (cfg.audio_habilitado) alAudioHabilitado();
        if (cfg.vista_previa_logo_habilitada) alVistaPreviaLogoHabilitada();
      } catch { /* fallback sin operador */ }
    }
    if (!chatwootActivo) return;
    if (!conversacion.id || typeof globalThis.WebSocket !== 'function' || typeof globalThis.location === 'undefined') {
      iniciarPolling();
      return;
    }
    const proto = globalThis.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const urlWs = proto + '//' + globalThis.location.host + BASE_ASISTENTE + '/'
      + encodeURIComponent(conversacion.id) + '/ws?desde=' + encodeURIComponent(String(cursorOperador));
    try {
      socket = new globalThis.WebSocket(urlWs);
      socket.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg && msg.texto) {
            cursorOperador += 1;
            alMensaje(msg.texto, msg.pasos);
          }
        } catch { alError('respuesta_inesperada'); /* mensaje mal formado ignorado */ }
      };
      socket.onerror = () => { if (socket) socket.close(); };
      /* 1000: el servidor cierra así al vencer la conversación; cualquier otro código es una caída. */
      socket.onclose = (ev) => {
        socket = null;
        if (ev?.code === 1000) { terminar(); return; }
        alError('websocket_caido');
        iniciarPolling();
      };
    } catch {
      socket = null;
      iniciarPolling();
    }
  }

  return { iniciar };
}
