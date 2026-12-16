// SPDX-License-Identifier: AGPL-3.0-or-later
/* Cliente HTTP del asistente «Cotizá online» (lógica pura + fetch). */

export const BASE_ASISTENTE = '/api/asistente/conversaciones';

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
      estado: cuerpo.estado,
    };
  }
  return {
    async iniciar(token) {
      return respuesta(await pedir(BASE_ASISTENTE, { token: token || '' }));
    },
    async decir(texto) {
      const limpio = String(texto || '').trim().slice(0, 500);
      if (!limpio || id === null) return { error: true, texto: '', opciones: [], estado: null };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(id) + '/mensajes';
      return respuesta(await pedir(url, { texto: limpio }));
    },
    async enviarAudio(archivo) {
      if (!archivo || id === null) return { error: true, texto: '', opciones: [], estado: null };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(id) + '/audio';
      return respuesta(await pedir(url, archivo, 'POST_AUDIO'));
    },
    async enviarContacto(datos) {
      if (!datos || id === null) {
        return { error: true, texto: '', opciones: [], estado: null, errores: [] };
      }
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(id) + '/contacto';
      const res = await pedir(url, datos);
      if (!res || res.ok !== true) {
        return {
          error: true,
          texto: '',
          opciones: [],
          estado: 'contacto',
          errores: Array.isArray(res && res.errores) ? res.errores : [],
        };
      }
      return respuesta(res);
    },
    async mensajesOperador(desde = 0) {
      if (id === null) return { mensajes: [], siguiente: desde };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(id) + '/mensajes?desde=' + encodeURIComponent(String(desde));
      const res = await pedir(url, null, 'GET');
      if (!res || res.ok !== true) return { mensajes: [], siguiente: desde };
      return {
        mensajes: Array.isArray(res.mensajes) ? res.mensajes : [],
        siguiente: typeof res.siguiente === 'number' ? res.siguiente : desde,
      };
    },
    get id() { return id; },
  };
}

export async function pedirJson(url, cuerpo, metodo = 'POST') {
  try {
    const opciones = {
      method: metodo,
      headers: { Accept: 'application/json' },
      credentials: 'same-origin',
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
