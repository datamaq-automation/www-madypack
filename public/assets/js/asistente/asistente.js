// SPDX-License-Identifier: AGPL-3.0-or-later
/* Asistente «Cotizá online» (SPEC 20, etapa 4). Sin dependencias ni scripts de terceros.
 *
 * - crearConversacion(): lógica pura, sin DOM. Habla con /api/asistente y entrega cada respuesta
 *   como {texto, opciones, estado}. Se prueba con Node.
 * - montar(): el adaptador del DOM. Solo se activa si #mp-asistente tiene data-habilitado="true"
 *   (encenderlo lo decide el dueño, junto con ASISTENTE_HABILITADO en el backend).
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
    get id() { return id; }
  };
}

async function pedirJson(url, cuerpo) {
  try {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(cuerpo),
      credentials: 'same-origin'
    });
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
  abrir.hidden = false;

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
  // En modo asistido (ES_WHATSAPP=false), los disparadores del chat y enlaces de WhatsApp abren el widget propio.
  const conectarApertura = (el) => {
    el.addEventListener('click', (evento) => { evento.preventDefault(); abrir.click(); });
  };
  doc.querySelectorAll('[data-abre-asistente]').forEach(conectarApertura);
  doc.querySelectorAll('.js-whatsapp').forEach(conectarApertura);
  abrir.addEventListener('click', () => {
    panel.hidden = false;
    abrir.setAttribute('aria-expanded', 'true');
    campo.focus();
    if (iniciada) return;
    iniciada = true;
    conToken(async (token) => mostrar(await conversacion.iniciar(token)));
  });
  form.addEventListener('submit', (evento) => {
    evento.preventDefault();
    const texto = campo.value;
    campo.value = '';
    if (texto.trim()) enviar(texto);
  });
  return { enviar };
}

if (typeof document !== 'undefined') montar(document, crearConversacion(pedirJson));
