// SPDX-License-Identifier: AGPL-3.0-or-later
/* Menú hamburguesa mobile: abrir, cerrar con Escape, clic fuera o al navegar. */

export function iniciarMenu(doc = document) {
  const boton = doc.querySelector('.mp-menu-btn');
  const nav = doc.getElementById('mp-nav');
  if (!boton || !nav) return;

  const fijarMenu = (abierto) => {
    nav.classList.toggle('is-open', abierto);
    boton.setAttribute('aria-expanded', String(abierto));
  };

  boton.addEventListener('click', () => {
    fijarMenu(!nav.classList.contains('is-open'));
  });
  nav.addEventListener('click', (e) => {
    if (e.target.closest('a')) fijarMenu(false);
  });
  doc.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && nav.classList.contains('is-open')) {
      fijarMenu(false);
      boton.focus();
    }
  });
  doc.addEventListener('click', (e) => {
    if (nav.classList.contains('is-open') && !nav.contains(e.target) && !boton.contains(e.target)) {
      fijarMenu(false);
    }
  });
}

if (typeof document !== 'undefined') {
  iniciarMenu();
}
