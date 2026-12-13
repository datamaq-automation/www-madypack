// SPDX-License-Identifier: AGPL-3.0-or-later
/* Configuración de medición (GA4, píxel de Meta, Google Ads y Google Tag Manager; las etiquetas se disparan desde GTM).
 * No se edita a mano: instalar.sh reemplaza los marcadores (__GA4__, __META_PIXEL__, __GOOGLE_ADS__, __GTM__) al instalar cada release, con MADY_GA4,
 * MADY_META_PIXEL, MADY_GOOGLE_ADS y MADY_GTM de
 * instalar.env (distinto en staging y en producción). Sin valor, el código no mide esa etiqueta.
 * En el repo quedan con marcador: el código los descarta y no se mide.
 * Solo mide en los dominios de "dominios". Para probar, abrir la página con ?probar-medicion=1. */
window.MP_MEDICION = {
  ga4: '__GA4__',
  metaPixel: '__META_PIXEL__',
  googleAds: '__GOOGLE_ADS__',
  gtm: '__GTM__',
  dominios: ['madypack.com.ar', 'www.madypack.com.ar']
};
