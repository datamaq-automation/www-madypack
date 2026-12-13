// SPDX-License-Identifier: AGPL-3.0-or-later
/* Configuración del formulario de cotización y del filtro del CTA.
 * No se edita a mano: instalar.sh reemplaza los marcadores con valores de instalar.env (distinto en
 * staging y en producción):
 * - __TURNSTILE_SITEKEY__ por MADY_TURNSTILE_SITEKEY: la clave PÚBLICA (site key) del widget de
 *   Cloudflare Turnstile; la clave secreta vive solo en el backend. Con el marcador sin reemplazar o
 *   vacío, el formulario funciona sin la verificación.
 * - __CTA_FILTRO__ por MADY_CTA_FILTRO (épica #474), booleano: false (por defecto) = el sitio actual,
 *   con WhatsApp como canal principal; true = «Escribinos» (correo) y el asistente como canales
 *   principales, y el WhatsApp se entrega después del filtro. Es el ÚNICO punto de lectura: solo la
 *   cadena exacta «true» activa el filtro; cualquier otra cosa, el marcador sin reemplazar o vacío es
 *   false. El resultado queda en window.MP_CTA_FILTRO (booleano) y en <html data-cta-filtro="true|false">
 *   antes de pintar. */
/* Token del sitio de Chatwoot (widget, épica #580): lo reemplaza instalar.sh con MADY_CHATWOOT_TOKEN
 * solo en modo asistido; en directo queda vacío y el widget no se monta. */
window.MP_FORMULARIO = {
  turnstileSitekey: '__TURNSTILE_SITEKEY__',
  ctaFiltro: '__CTA_FILTRO__',
  chatwootToken: '__CHATWOOT_TOKEN__'
};
window.MP_CTA_FILTRO = window.MP_FORMULARIO.ctaFiltro === 'true';
document.documentElement.setAttribute('data-cta-filtro', String(window.MP_CTA_FILTRO));
