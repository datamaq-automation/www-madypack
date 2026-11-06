/* Configuración de medición (GA4 y píxel de Meta).
 * No se edita a mano: instalar.sh reemplaza los marcadores __GA4__ y __META_PIXEL__ al instalar
 * cada release, con MADY_GA4 y MADY_META_PIXEL de instalar.env (distinto en staging y en producción).
 * En el repo quedan con marcador: el código los descarta y no se mide.
 * Solo mide en los dominios de "dominios". Para probar, abrir la página con ?probar-medicion=1. */
window.MP_MEDICION = {
  ga4: '__GA4__',
  metaPixel: '__META_PIXEL__',
  dominios: ['madypack.com.ar', 'www.madypack.com.ar']
};
