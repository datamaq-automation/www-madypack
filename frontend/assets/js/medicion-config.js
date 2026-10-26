/* IDs de medición del sitio. Son configuración externa: el código de medicion.js no los lleva.
   Un valor vacío significa que esa etiqueta no se carga nunca. El instalador reemplaza los
   marcadores por los valores de instalar.env al armar el release (en staging quedan vacíos). */
window.MADYPACK_MEDICION = {
  ga4: '__GA4__',
  googleAds: '__GOOGLE_ADS__',
  googleAdsConversion: '__ADS_CONVERSION__',
  googleAdsConversionFormulario: '__ADS_CONVERSION_FORMULARIO__',
  clarity: '__CLARITY__',
  metaPixel: '__META_PIXEL__',
  gtm: '__GTM__'
};
