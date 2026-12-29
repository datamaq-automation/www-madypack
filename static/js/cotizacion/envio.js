// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador HTTP y medición para el envío de cotizaciones. */

import { lineasConCantidad, totalUnidades, unidadesDe } from './dominio.js';

export function enviarCotizacion({
  form,
  started,
  startTime,
  lineas,
  vista,
  verificacion,
  esFiltro,
  fetchFn = window.fetch,
  track = window.mpTrack,
  debug = window.mpDebug,
}) {
  started.value = String(Date.now() - startTime);
  vista.fijarEnviando(true);

  /* El servidor recibe el número que muestra el total, sin el punto de miles. */
  const cuerpo = new FormData(form);
  lineas.todas().forEach((l) => {
    const cantidad = lineas.cantidad(l);
    cuerpo.set(cantidad.name, String(unidadesDe(cantidad.value) ?? cantidad.value));
  });

  let codigoHttp = 0;
  return fetchFn(form.action, {
    method: 'POST',
    body: cuerpo,
    headers: { Accept: 'application/json' },
  })
    .then((r) => {
      codigoHttp = r.status;
      return r.json().catch(() => ({ ok: false }));
    })
    .then((data) => {
      debug('respuesta', {
        codigo: codigoHttp,
        ok: Boolean(data && data.ok),
        errores: data && data.errores,
      });
      if (!(data && data.ok)) {
        track('generate_lead_error', { form_name: 'cotizacion', motivo: 'rechazo_servidor' });
        return vista.mostrarFallo(esFiltro);
      }
      const cantidades = lineas.todas().map((l) => lineas.cantidad(l).value);
      const total = totalUnidades(cantidades);
      const tipos = lineasConCantidad(cantidades);
      vista.mostrarExito();
      if (data.id_transaccion === null || data.id_transaccion === undefined) {
        debug('descarte', { motivo: 'sin cotización guardada' });
        return undefined;
      }
      track('pedido', {
        tipos_de_bolsa: tipos,
        unidades: total,
        content_name: 'Cotización web',
        id_transaccion: data.id_transaccion,
        valor_estimado: data.valor_estimado,
        form_name: 'cotizacion',
        page_location: location.origin + location.pathname,
        cantidad_items: tipos,
        tiene_precio: data.valor_estimado !== null && data.valor_estimado !== undefined,
      });
      return undefined;
    })
    .catch(() => {
      debug('red', { motivo: 'sin respuesta o respuesta inválida' });
      track('generate_lead_error', { form_name: 'cotizacion', motivo: 'error_de_red' });
      vista.mostrarFallo(esFiltro);
    })
    .then(() => {
      if (verificacion) verificacion.reiniciar();
      vista.fijarEnviando(false);
    });
}
