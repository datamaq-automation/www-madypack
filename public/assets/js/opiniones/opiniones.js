// SPDX-License-Identifier: AGPL-3.0-or-later
/* Adaptador DOM + fetch para reseñas de Google (las entrega el backend en JSON). */

import {
  esUrlSegura,
  filtrarResenasValidas,
  formatearResumen,
  normalizarEstrellas,
} from './dominio.js';

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

function renderEstrellas(cantidad) {
  const n = normalizarEstrellas(cantidad);
  const s = el('p', 'mp-review__stars');
  s.setAttribute('role', 'img');
  s.setAttribute('aria-label', `${n} de 5 estrellas`);
  for (let i = 0; i < 5; i += 1) {
    const star = el('span', i < n ? 'is-on' : '', '★');
    star.setAttribute('aria-hidden', 'true');
    s.appendChild(star);
  }
  return s;
}

export function iniciarOpiniones(doc = document, fetchFn = window.fetch) {
  const box = doc.querySelector('.mp-reviews');
  /* Con la sección oculta no se pide /api/resenas (no existe todavía: Issue #28). */
  if (!box || !fetchFn || box.closest('[hidden]')) return;

  const list = box.querySelector('.mp-reviews__list');
  const summary = box.querySelector('.mp-reviews__summary');
  const link = box.querySelector('.js-reviews-link');

  fetchFn(box.dataset.endpoint, { headers: { Accept: 'application/json' } })
    .then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    })
    .then((data) => {
      const items = filtrarResenasValidas(data, 3);
      if (!items.length) return;

      items.forEach((r) => {
        const li = el('li', 'mp-review');
        const fig = el('figure', 'mp-review__card');
        fig.appendChild(renderEstrellas(r.estrellas));
        const quote = el('blockquote', 'mp-review__text');
        quote.appendChild(el('p', '', `"${String(r.texto).trim()}"`));
        fig.appendChild(quote);
        const cap = el('figcaption', 'mp-review__author');
        cap.appendChild(el('span', 'mp-review__name', r.autor));
        cap.appendChild(
          el('span', 'mp-review__meta', r.fecha ? `${r.fecha} · Google` : 'Reseña de Google'),
        );
        fig.appendChild(cap);
        li.appendChild(fig);
        list.appendChild(li);
      });
      list.hidden = false;

      const textoResumen = formatearResumen(data.promedio, data.total);
      if (textoResumen) {
        summary.textContent = textoResumen;
        summary.hidden = false;
      }
      if (esUrlSegura(data.url)) link.href = data.url;
      link.firstChild.nodeValue = 'Ver todas las reseñas en Google ';
    })
    .catch(() => {
      /* el backend no respondió: queda el link a Google */
    });
}

if (typeof document !== 'undefined') {
  iniciarOpiniones();
}
