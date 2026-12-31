// SPDX-License-Identifier: AGPL-3.0-or-later
/* Cliente HTTP del asistente «Cotizá online» (lógica pura + fetch). */

export const BASE_ASISTENTE = '/api/asistente/conversaciones';

/* Campos que el servidor rechazó: `errores` (reglas del pedido) o `detail` (formato, de FastAPI). */
function camposRechazados(res) {
  if (res && Array.isArray(res.errores)) return res.errores;
  if (res && Array.isArray(res.detail)) return res.detail.map((d) => (Array.isArray(d.loc) ? d.loc.at(-1) : ''));
  return [];
}

export function crearConversacion(pedir) {
  let id = null;
  // Se resuelve cuando termina `iniciar` (con sesión o con error). Un mensaje que llega antes
  // espera aquí: si no, se descartaba con error mientras /conversaciones seguía en vuelo (staging).
  let iniciado = false;
  let terminoInicio;
  const inicioTerminado = new Promise((resolver) => { terminoInicio = resolver; });
  function respuesta(cuerpo) {
    if (cuerpo?.inexistente) id = null;   // la conversación ya no está: se empieza otra
    if (!cuerpo || cuerpo.ok !== true) {
      return { error: true, inexistente: Boolean(cuerpo?.inexistente), texto: '', opciones: [], estado: null };
    }
    id = cuerpo.id;
    const r = cuerpo.respuesta || {};
    return {
      error: false,
      texto: typeof r.texto === 'string' ? r.texto : '',
      opciones: Array.isArray(r.opciones) ? r.opciones.map(String) : [],
      estado: cuerpo.estado,
    };
  }
  async function sesionLista() {
    if (id === null && iniciado) await inicioTerminado;
    return id;
  }
  return {
    async iniciar(token) {
      iniciado = true;
      try {
        return respuesta(await pedir(BASE_ASISTENTE, { token: token || '' }));
      } finally {
        terminoInicio();
      }
    },
    async decir(texto) {
      const limpio = String(texto || '').trim().slice(0, 500);
      if (!limpio) return { error: true, texto: '', opciones: [], estado: null };
      const sesion = await sesionLista();
      if (sesion === null) return { error: true, texto: '', opciones: [], estado: null };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(sesion) + '/mensajes';
      return respuesta(await pedir(url, { texto: limpio }));
    },
    async enviarAudio(archivo) {
      if (!archivo) return { error: true, texto: '', opciones: [], estado: null };
      const sesion = await sesionLista();
      if (sesion === null) return { error: true, texto: '', opciones: [], estado: null };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(sesion) + '/audio';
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
          errores: camposRechazados(res),
        };
      }
      return respuesta(res);
    },
    async mensajesOperador(desde = 0) {
      if (id === null) return { mensajes: [], siguiente: desde };
      const url = BASE_ASISTENTE + '/' + encodeURIComponent(id) + '/mensajes?desde=' + encodeURIComponent(String(desde));
      const res = await pedir(url, null, 'GET');
      if (res?.inexistente) return { mensajes: [], siguiente: desde, inexistente: true };
      if (!res || res.ok !== true) return { mensajes: [], siguiente: desde };
      return {
        mensajes: Array.isArray(res.mensajes) ? res.mensajes : [],
        siguiente: typeof res.siguiente === 'number' ? res.siguiente : desde,
      };
    },
    get id() { return id; },
  };
}

/* Si la conversación ya no está en el servidor, se abre otra y se repite el pedido una sola vez. */
export async function conReintento(pedido, reabrir) {
  const r = await pedido();
  if (!r?.inexistente) return r;
  return (await reabrir()) ? pedido() : r;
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
    if (r.status === 404) return { ok: false, inexistente: true };
    return await r.json();
  } catch {
    return null;
  }
}
