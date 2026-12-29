// SPDX-License-Identifier: AGPL-3.0-or-later
/* Composición del formulario de cotización: registra bloqueo nativo y conecta dominio y adaptadores. */

import { crearLineas } from './lineas.js';
import { formatearUnidades, mensajeDeCampo, textoMinimo, tipoDeCampo } from './formulario.js';
import { leerLimites } from './limites.js';
import {
  construirHtmlFallo,
  construirHtmlMinimo,
  construirOrigen,
  resumirPedido,
} from './validacion.js';
import { crearVistaCotizacion } from './vista.js';
import { iniciarVerificacion } from './verificacion.js';
import { enviarCotizacion } from './envio.js';

export function iniciarCotizacion(doc = document, win = window) {
  const form = doc.getElementById('mp-form');
  if (!form) return;

  const { maxBolsas, cantidadMinima } = leerLimites(doc);
  const esFiltro = Boolean(win.MP_CTA_FILTRO);
  const area = doc.querySelector('.js-form-area');
  const success = doc.getElementById('mp-success');
  const status = doc.getElementById('mp-form-status');
  const submitBtn = form.querySelector('button[type="submit"]');
  const started = doc.getElementById('mp-t');
  const list = doc.getElementById('mp-order-list');
  const addBtn = doc.getElementById('mp-add-line');
  const totalBox = doc.getElementById('mp-order-total');

  const track = win.mpTrack || (() => {});
  const debug = win.mpDebug || (() => {});
  let startTime = Date.now();

  /* Origen de la visita (SPEC 08): campos ocultos sin almacenamiento en el navegador. */
  const valoresOrigen = construirOrigen(
    win.location.pathname,
    win.location.search,
    doc.referrer,
    win.location.hostname,
  );
  Object.keys(valoresOrigen).forEach((nombre) => {
    const campo = doc.createElement('input');
    campo.type = 'hidden';
    campo.name = nombre;
    campo.value = valoresOrigen[nombre];
    form.appendChild(campo);
  });

  const vista = crearVistaCotizacion({ doc, form, area, success, status, submitBtn, totalBox });
  let lineas = null;
  const actualizarTotal = () => {
    const cants = lineas.todas().map((l) => lineas.cantidad(l).value);
    const { total, tipos } = resumirPedido(cants, cantidadMinima);
    vista.actualizarTotal(total, tipos, cantidadMinima);
  };
  lineas = crearLineas({
    lista: list,
    botonAgregar: addBtn,
    molde: list.querySelector('.mp-line'),
    maximo: maxBolsas,
    alRenumerar: actualizarTotal,
  });

  addBtn.addEventListener('click', () => {
    const line = lineas.agregar();
    if (line) line.querySelector('select').focus();
  });
  list.addEventListener('click', (e) => {
    const rm = e.target.closest('.mp-line__remove');
    if (!rm) return;
    lineas.quitar(rm.closest('.mp-line')).querySelector('select').focus();
  });

  const verificacion = iniciarVerificacion({
    doc,
    win,
    form,
    alCompletar: () => {
      if (/robot/.test(status.textContent)) vista.limpiarEstado();
    },
  });

  const vigilar = (input) => {
    input.addEventListener('blur', () => {
      if (input.value || input.validity.badInput) vista.mostrarErrorCampo(input, mensajeDeCampo(input));
    });
    input.addEventListener('input', () => {
      if (input.getAttribute('aria-invalid')) vista.mostrarErrorCampo(input, mensajeDeCampo(input));
    });
  };
  ['mp-nombre', 'mp-email', 'mp-celular'].forEach((id) => vigilar(doc.getElementById(id)));

  list.addEventListener('input', (e) => {
    if (tipoDeCampo(e.target.name) !== 'cantidad') return;
    actualizarTotal();
    if (/pedido mínimo/.test(status.textContent) && !/is-low/.test(totalBox.className)) vista.limpiarEstado();
    if (e.target.getAttribute('aria-invalid')) vista.mostrarErrorCampo(e.target, mensajeDeCampo(e.target));
  });
  list.addEventListener('focusout', (e) => {
    if (tipoDeCampo(e.target.name) === 'cantidad' && e.target.value) {
      vista.mostrarErrorCampo(e.target, mensajeDeCampo(e.target));
    }
  });

  doc.querySelectorAll('.mp-card').forEach((card) => {
    card.addEventListener('click', () => {
      const line =
        lineas.todas().filter(lineas.vacia)[0] ||
        lineas.agregar() ||
        lineas.todas()[lineas.todas().length - 1];
      ['papel', 'manija', 'logo'].forEach((f) => {
        if (card.dataset[f]) line.querySelector(`[name$="[${f}]"]`).value = card.dataset[f];
      });
      setTimeout(() => line.querySelector('[name$="[medida]"]').focus({ preventScroll: true }), 400);
    });
  });

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    vista.limpiarEstado();
    lineas.descartarVacias();
    track('form_submit_attempt', { form_name: 'cotizacion', cantidad_items: lineas.todas().length });

    const inputs = ['mp-nombre', 'mp-email', 'mp-celular'].map((id) => doc.getElementById(id));
    lineas.todas().forEach((l) => inputs.push(lineas.cantidad(l)));
    let primero = null;
    inputs.forEach((input) => {
      const msg = mensajeDeCampo(input);
      vista.mostrarErrorCampo(input, msg);
      if (msg && !primero) primero = input;
    });
    if (primero) {
      debug('validacion', { campo: primero.id || 'linea', motivo: 'campo con error' });
      primero.focus();
      return;
    }

    const { total, cumpleMinimo } = resumirPedido(
      lineas.todas().map((l) => lineas.cantidad(l).value),
      cantidadMinima,
    );
    if (!cumpleMinimo) {
      debug('minimo', { motivo: `menos de ${formatearUnidades(cantidadMinima)} unidades en total`, unidades: total });
      actualizarTotal();
      vista.mostrarErrorHtml(construirHtmlMinimo(total, cantidadMinima, esFiltro, vista.urlWhatsapp(), textoMinimo));
      lineas.cantidad(lineas.todas()[0]).focus();
      return;
    }

    const estadoVerificacion = verificacion ? verificacion.estado() : null;
    if (estadoVerificacion === 'cargando') {
      debug('verificacion', { motivo: 'todavía cargando' });
      vista.mostrarErrorTexto('La verificación todavía está cargando. Esperá unos segundos y tocá Enviar de nuevo.');
      doc.getElementById('mp-verificacion').scrollIntoView({ block: 'center' });
      return;
    }
    if (estadoVerificacion === 'pendiente') {
      debug('verificacion', { motivo: 'casilla de verificación sin marcar' });
      vista.mostrarErrorTexto('Confirmá que no sos un robot: tocá la casilla de verificación, arriba del botón.');
      doc.getElementById('mp-verificacion').scrollIntoView({ block: 'center' });
      return;
    }
    if (estadoVerificacion === 'fallo') {
      /* Turnstile no está disponible (bloqueador o error): se envía sin token y decide el servidor. */
      debug('verificacion', { motivo: 'sin verificación, envío sin token' });
    }

    enviarCotizacion({ form, started, startTime, lineas, vista, verificacion, esFiltro, fetchFn: win.fetch, track, debug });
  });

  doc.getElementById('mp-new-quote').addEventListener('click', () => {
    startTime = Date.now();
    vista.reiniciar(lineas);
  });

  const params = new URLSearchParams(win.location.search);
  if (esFiltro) {
    const estado = doc.getElementById('mp-escribinos-estado');
    if (params.get('enviado') === '1') estado.textContent = '¡Gracias! Recibimos tu consulta y te respondemos por e-mail muy pronto.';
    else if (params.has('error')) estado.textContent = 'No pudimos enviar tu consulta. Revisá los datos e intentá de nuevo.';
    if (params.has('enviado') || params.has('error')) win.history.replaceState(null, '', `${win.location.pathname}#escribinos`);
  } else {
    if (params.get('enviado') === '1') vista.mostrarExito();
    else if (params.has('error')) vista.mostrarErrorHtml(construirHtmlFallo(false, vista.urlWhatsapp()));
    if (params.has('enviado') || params.has('error')) win.history.replaceState(null, '', `${win.location.pathname}#cotizar`);
  }
}

if (typeof document !== 'undefined') {
  iniciarCotizacion();
}
