/* Configuración del formulario de cotización.
 * No se edita a mano: instalar.sh reemplaza __TURNSTILE_SITEKEY__ por MADY_TURNSTILE_SITEKEY de
 * instalar.env (distinto en staging y en producción). Es la clave PÚBLICA (site key) del widget de
 * Cloudflare Turnstile; la clave secreta vive solo en el backend.
 * Con el marcador sin reemplazar o vacío, el formulario funciona sin la verificación. */
window.MP_FORMULARIO = {
  turnstileSitekey: '__TURNSTILE_SITEKEY__'
};
