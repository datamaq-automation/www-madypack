/* Configuración del formulario de cotización y del modo del CTA.
 * No se edita a mano: instalar.sh reemplaza los marcadores con valores de instalar.env (distinto en
 * staging y en producción):
 * - __TURNSTILE_SITEKEY__ por MADY_TURNSTILE_SITEKEY: la clave PÚBLICA (site key) del widget de
 *   Cloudflare Turnstile; la clave secreta vive solo en el backend. Con el marcador sin reemplazar o
 *   vacío, el formulario funciona sin la verificación.
 * - __CTA_MODO__ por MADY_CTA_MODO (épica #474): «original» (WhatsApp es el CTA principal, #397) o
 *   «filtro» (CTA «Escribinos» y asistente; el WhatsApp se entrega tras el filtro). Es el ÚNICO punto
 *   de lectura del modo: cualquier otro valor, el marcador sin reemplazar o un valor vacío dan
 *   «original». El resultado queda en window.MP_CTA_MODO y en <html data-cta-modo="…"> antes de pintar. */
window.MP_FORMULARIO = {
  turnstileSitekey: '__TURNSTILE_SITEKEY__',
  ctaModo: '__CTA_MODO__'
};
window.MP_CTA_MODO = window.MP_FORMULARIO.ctaModo === 'filtro' ? 'filtro' : 'original';
document.documentElement.setAttribute('data-cta-modo', window.MP_CTA_MODO);
