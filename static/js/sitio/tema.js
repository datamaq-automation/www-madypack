// SPDX-License-Identifier: AGPL-3.0-or-later
/* Control del switch de modo claro/oscuro (el estado inicial antes de pintar vive en <head>). */

const CLAVE_TEMA = 'madypack-theme';

export function iniciarTema(doc = document, win = window) {
  const root = doc.documentElement;
  const toggle = doc.querySelector('.mp-theme-toggle');
  if (!toggle) return;

  const mq = win.matchMedia ? win.matchMedia('(prefers-color-scheme: dark)') : null;
  const actual = () => {
    const forzado = root.getAttribute('data-theme');
    if (forzado) return forzado;
    return mq && mq.matches ? 'dark' : 'light';
  };
  const sincronizar = () => {
    toggle.setAttribute('aria-pressed', String(actual() === 'dark'));
  };

  toggle.addEventListener('click', () => {
    const siguiente = actual() === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', siguiente);
    try {
      win.localStorage.setItem(CLAVE_TEMA, siguiente);
    } catch {
      /* almacenamiento bloqueado por el navegador */
    }
    sincronizar();
  });

  if (mq) {
    const alCambiar = () => {
      if (!root.getAttribute('data-theme')) sincronizar();
    };
    if (mq.addEventListener) {
      mq.addEventListener('change', alCambiar);
    } else if (mq.addListener) {
      mq.addListener(alCambiar);
    }
  }
  sincronizar();
}

if (typeof document !== 'undefined') {
  iniciarTema();
}
