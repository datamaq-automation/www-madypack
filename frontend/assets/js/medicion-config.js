/* IDs de medición del sitio. Son configuración externa: el código de medicion.js no los lleva.
   Un valor vacío significa que esa etiqueta no se carga nunca. No inventar IDs: completar solo con
   los reales que entregue el dueño. */
window.MADYPACK_MEDICION = {
  ga4: '',                  // Google Analytics 4, formato G-XXXXXXXXXX
  googleAds: '',            // Google Ads, formato AW-XXXXXXXXX
  googleAdsConversion: '',  // Etiqueta de conversión de Google Ads (solo la parte después de AW-XXXXXXXXX/)
  clarity: '',              // ID de proyecto de Microsoft Clarity
  metaPixel: ''             // ID numérico del píxel de Meta
};
