// SPDX-License-Identifier: AGPL-3.0-or-later
/* Control del switch de modo claro/oscuro (el estado inicial antes de pintar vive en <head>). */

const CLAVE_TEMA = 'madypack-theme';
/* Tope de espera de los íconos al cambiar de tema: con la red caída, el botón responde igual. */
const ESPERA_MAXIMA_MS = 3000;

/* Los íconos de cada tema llevan loading="lazy": el navegador no descarga los que el CSS oculta.
 * Antes de mostrar el otro tema se piden sus íconos, solo los de los pares cuya variante visible ya
 * cargó (los demás están lejos de la pantalla y se cargan al acercarse). */
export function cargarIconos(doc, tema) {
  const oculta = tema === 'dark' ? '.mp-only-dark' : '.mp-only-light';
  const visible = tema === 'dark' ? '.mp-only-light' : '.mp-only-dark';
  const cargada = (img) => img.complete && img.naturalWidth > 0;
  const pedidos = [];
  doc.querySelectorAll(oculta).forEach((img) => {
    const par = img.parentElement.querySelector(visible);
    if (cargada(img) || (par && !cargada(par))) return;
    img.loading = 'eager';
    pedidos.push(img.decode().catch(() => {}));
  });
  return Promise.all(pedidos);
}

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

  const contrario = () => (actual() === 'dark' ? 'light' : 'dark');
  const aplicar = (tema) => {
    root.setAttribute('data-theme', tema);
    try {
      win.localStorage.setItem(CLAVE_TEMA, tema);
    } catch {
      /* almacenamiento bloqueado por el navegador */
    }
    sincronizar();
  };

  /* Al acercarse al botón ya se piden los íconos: en general, el clic los encuentra cargados. */
  ['pointerenter', 'pointerdown', 'focus'].forEach((evento) => {
    toggle.addEventListener(evento, () => {
      cargarIconos(doc, contrario());
    });
  });

  let cambiando = false;
  toggle.addEventListener('click', async () => {
    if (cambiando) return;
    cambiando = true;
    const siguiente = contrario();
    let tope;
    try {
      await Promise.race([
        cargarIconos(doc, siguiente),
        new Promise((listo) => {
          tope = win.setTimeout(listo, ESPERA_MAXIMA_MS);
        }),
      ]);
    } finally {
      win.clearTimeout(tope);
      cambiando = false;
      aplicar(siguiente);
    }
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
