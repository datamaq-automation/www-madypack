// SPDX-License-Identifier: AGPL-3.0-or-later
/* Reglas puras de validación, origen y mensajes de cotización (sin DOM ni red). */

export const MIN_TOTAL_PEDIDO = 1000;

export function resumirPedido(cantidades, minTotal = MIN_TOTAL_PEDIDO) {
  let total = 0;
  let tipos = 0;
  for (const raw of cantidades) {
    const n = parseInt(raw, 10);
    if (n > 0) {
      total += n;
      tipos += 1;
    }
  }
  return { total, tipos, cumpleMinimo: total >= minTotal };
}

export function esClaveTurnstileValida(clave) {
  return /^[0-9]x[A-Za-z0-9_-]{10,}$/.test(String(clave || ''));
}

export function construirOrigen(pathname, search, referrer, hostname) {
  const PARAMS = ['utm_source', 'utm_medium', 'utm_campaign', 'gclid'];
  const q = new URLSearchParams(search || '');
  const valores = { pagina_entrada: String(pathname || '').slice(0, 300), referrer: '' };
  PARAMS.forEach((k) => {
    valores[k] = (q.get(k) || '').slice(0, 300);
  });
  try {
    const host = referrer ? new URL(referrer).hostname : '';
    if (host && host !== hostname) valores.referrer = host;
  } catch {
    /* referrer ilegible: se manda vacío */
  }
  return valores;
}

export function construirHtmlFallo(esFiltro, whatsappHref) {
  if (esFiltro) {
    return (
      'No pudimos enviar tu solicitud. Probá de nuevo en unos minutos o ' +
      '<a href="#escribinos">escribinos</a>.'
    );
  }
  const href = whatsappHref || '#escribinos';
  return (
    'No pudimos enviar tu solicitud. Probá de nuevo en unos minutos o escribinos por ' +
    `<a href="${href}" target="_blank" rel="noopener">WhatsApp</a>.`
  );
}

export function construirHtmlMinimo(total, minTotal, esFiltro, whatsappHref, textoMinimoFn) {
  if (!esFiltro && whatsappHref) {
    return textoMinimoFn(total, minTotal, whatsappHref);
  }
  return (
    `El pedido mínimo es de ${minTotal.toLocaleString('es-AR')} unidades en total (ahora suma ` +
    `${total.toLocaleString('es-AR')}). Para pedidos más chicos, <a href="#escribinos">escribinos</a>.`
  );
}
