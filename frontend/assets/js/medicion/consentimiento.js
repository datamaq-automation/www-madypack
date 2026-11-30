/* Decisiones de consentimiento y de medición. Funciones puras: sin DOM, sin red, sin globales.
 * medicion.js las usa para decidir qué cargar; las pruebas en Node las ejecutan directamente. */

export const CLAVE_CONSENTIMIENTO = 'madypack-cookies';

const FORMATO_GA4 = /^G-[A-Z0-9]+$/i;
const FORMATO_PIXEL = /^\d{6,20}$/;
const FORMATO_ADS = /^AW-\d+$/;
const FORMATO_GTM = /^GTM-[A-Z0-9]+$/;
const FORMATO_ETIQUETA = /^[A-Za-z0-9_-]+$/;

const valorSi = (formato, valor) => (formato.test(valor || '') ? valor : '');

/* Normaliza window.MP_MEDICION: cada ID que no tiene el formato esperado queda vacío y no se usa. */
export function configValida(cfg) {
  const c = cfg || {};
  const ads = valorSi(FORMATO_ADS, c.googleAds);
  const etiqueta = (valor) => valorSi(FORMATO_ETIQUETA, valor);
  return {
    ga4: valorSi(FORMATO_GA4, c.ga4),
    pixel: valorSi(FORMATO_PIXEL, c.metaPixel),
    ads: ads,
    adsConversion: ads
      ? { whatsapp: etiqueta(c.googleAdsConversion), formulario: etiqueta(c.googleAdsConversionFormulario) }
      : null,
    gtm: valorSi(FORMATO_GTM, c.gtm),
    /* false: el sitio no envía directo a GA4, Meta ni Ads (lo hace GTM desde el dataLayer). Por defecto, envía. */
    envioDirecto: c.envioDirecto !== false,
    dominios: c.dominios || [],
  };
}

export function sinWww(host) {
  return String(host).replace(/^www\./, '');
}

/* ?probar-medicion=1 fuerza la medición fuera de los dominios (para probar en staging o en local). */
export function pruebaForzada(busqueda) {
  return /[?&]probar-medicion=1\b/.test(busqueda || '');
}

/* ¿Hay algo que medir y estamos en un dominio permitido (o en modo de prueba)? */
export function debeMedir(cfg, host, busqueda) {
  const hayEtiquetas = Boolean(cfg.ga4 || cfg.pixel || cfg.ads || cfg.gtm);
  const enDominio = (cfg.dominios || []).some((d) => sinWww(d) === sinWww(host));
  return hayEtiquetas && (enDominio || pruebaForzada(busqueda));
}

/* Para ?probar-medicion=1: por qué no se mide en esta página (null si sí se mide). Solo se muestra en consola. */
export function motivoSinMedicion(cfg, host, busqueda) {
  if (!(cfg.ga4 || cfg.pixel || cfg.ads || cfg.gtm)) return 'no hay etiquetas con ID válido en la configuración';
  const enDominio = (cfg.dominios || []).some((d) => sinWww(d) === sinWww(host));
  if (!enDominio && !pruebaForzada(busqueda)) return 'el dominio ' + host + ' no está en la lista de dominios';
  return null;
}

/* Para ?probar-medicion=1: por qué un evento no sale (null si sale). */
export function motivoSinEnvio({ cargado, nombreEvento, conocido }) {
  if (!cargado) return 'sin consentimiento: el visitante no aceptó la medición (o todavía no respondió el aviso)';
  if (!conocido) return 'evento desconocido: ' + nombreEvento;
  return null;
}

/* Lo que se decide al entrar según la elección guardada:
 * 'si' carga la medición; 'no' no carga nada ni muestra el aviso; cualquier otra cosa muestra el aviso. */
export function decisionGuardada(valorGuardado) {
  if (valorGuardado === 'si') return 'cargar';
  if (valorGuardado === 'no') return 'sin_medicion';
  return 'mostrar_aviso';
}

/* Botón del aviso: solo "si" acepta; cualquier otro valor cuenta como rechazo. */
export function valorDelBoton(atributoConsent) {
  return atributoConsent === 'si' ? 'si' : 'no';
}

/* Consent Mode v2: los cuatro campos que leen las etiquetas de Google. */
const CAMPOS_CONSENT = ['ad_storage', 'ad_user_data', 'ad_personalization', 'analytics_storage'];

function estadoConsent(estado) {
  return Object.fromEntries(CAMPOS_CONSENT.map((campo) => [campo, estado]));
}

/* Valor por defecto, antes de inyectar cualquier etiqueta de Google: todo denegado. */
export function consentPorDefecto() {
  return { ...estadoConsent('denied'), wait_for_update: 500 };
}

/* Actualización tras aceptar: 'si' concede todo; cualquier otro valor deniega todo. */
export function consentActualizado(valor) {
  return estadoConsent(valor === 'si' ? 'granted' : 'denied');
}
