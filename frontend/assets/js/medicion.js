/* Consentimiento de cookies y carga de etiquetas de medición.
   Orden: 1) Consent Mode v2 con todo en "denied"; 2) el banner; 3) las etiquetas solo tras "Aceptar".
   Los IDs vienen de medicion-config.js. Una etiqueta sin ID no se carga nunca. */
(function () {
  var CLAVE = 'madypack-consentimiento';
  var CFG = window.MADYPACK_MEDICION || {};
  var banner = document.getElementById('mp-consent');
  var eleccion = null;       // 'aceptado' | 'rechazado' | null (todavía no eligió)
  var activada = false;      // ya se instalaron las etiquetas aceptadas
  var googleActivo = false;  // GA4 y/o Google Ads cargados
  var clarityActivo = false;
  var metaActivo = false;

  /* --- Consent Mode v2: todo denegado antes de cargar cualquier etiqueta ---- */
  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  gtag('consent', 'default', {
    ad_storage: 'denied',
    ad_user_data: 'denied',
    ad_personalization: 'denied',
    analytics_storage: 'denied',
    functionality_storage: 'denied',
    personalization_storage: 'denied',
    security_storage: 'denied'
  });

  /* --- Almacenamiento de la elección (puede no estar disponible) ------------ */
  function leerEleccion() {
    try { return localStorage.getItem(CLAVE); } catch (e) { return null; }
  }
  function guardarEleccion(valor) {
    try { localStorage.setItem(CLAVE, valor); } catch (e) {}
  }

  /* --- Carga de scripts de terceros (solo después de Aceptar) --------------- */
  function cargarScript(src, alCargar) {
    var s = document.createElement('script');
    s.async = true;
    s.src = src;
    if (alCargar) s.onload = alCargar;
    document.head.appendChild(s);
  }

  function cargarGoogle() {
    if (!CFG.ga4 && !CFG.googleAds) return;
    cargarScript('https://www.googletagmanager.com/gtag/js?id=' + (CFG.ga4 || CFG.googleAds));
    gtag('js', new Date());
    if (CFG.ga4) gtag('config', CFG.ga4);
    if (CFG.googleAds) gtag('config', CFG.googleAds);
    googleActivo = true;
  }

  function cargarClarity() {
    window.clarity = window.clarity || function () {
      (window.clarity.q = window.clarity.q || []).push(arguments);
    };
    // El visitante aceptó: se le avisa a Clarity para que pueda poner sus cookies (documentación de consentimiento de Clarity).
    cargarScript('https://www.clarity.ms/tag/' + CFG.clarity, function () {
      window.clarity('consent');
    });
    clarityActivo = true;
  }

  function cargarMetaPixel() {
    if (!window.fbq) {
      var fbq = function () {
        if (fbq.callMethod) fbq.callMethod.apply(fbq, arguments); else fbq.queue.push(arguments);
      };
      fbq.push = fbq;
      fbq.loaded = true;
      fbq.version = '2.0';
      fbq.queue = [];
      window.fbq = fbq;
      if (!window._fbq) window._fbq = fbq;
    }
    cargarScript('https://connect.facebook.net/en_US/fbevents.js');
    window.fbq('init', CFG.metaPixel);
    window.fbq('track', 'PageView');
    metaActivo = true;
  }

  function activarMedicion() {
    if (activada) return;
    activada = true;
    // El visitante aceptó: analítica y publicidad pasan a "granted". El resto se mantiene denegado.
    gtag('consent', 'update', {
      analytics_storage: 'granted',
      ad_storage: 'granted',
      ad_user_data: 'granted',
      ad_personalization: 'granted'
    });
    cargarGoogle();
    if (CFG.clarity) cargarClarity();
    if (CFG.metaPixel) cargarMetaPixel();
  }

  function decidir(valor) {
    eleccion = valor;
    guardarEleccion(valor);
    banner.hidden = true;
    if (valor === 'aceptado') activarMedicion();
  }

  banner.addEventListener('click', function (e) {
    var boton = e.target.closest('[data-consentimiento]');
    if (boton) decidir(boton.getAttribute('data-consentimiento'));
  });

  /* --- Eventos. Cada uno llega solo a las etiquetas que están instaladas ---- */
  // Sin consentimiento no hay etiquetas, así que las banderas siguen en false y nada se envía.
  function medir(nombre, parametros) {
    if (googleActivo) gtag('event', nombre, parametros);
    if (metaActivo) window.fbq('trackCustom', nombre, parametros);
    if (clarityActivo) window.clarity('event', nombre);
  }

  var cotizacionRegistrada = false; // un envío exitoso cuenta una sola vez por página
  function registrarCotizacion() {
    if (cotizacionRegistrada) return;
    cotizacionRegistrada = true;
    if (googleActivo) {
      gtag('event', 'generate_lead');
      if (CFG.googleAds && CFG.googleAdsConversionFormulario) {
        gtag('event', 'conversion', { send_to: CFG.googleAds + '/' + CFG.googleAdsConversionFormulario });
      }
    }
    if (metaActivo) window.fbq('track', 'Lead');
    if (clarityActivo) window.clarity('event', 'cotizacion_enviada');
  }

  // Sección donde ocurrió el clic (header, cotizar, contacto…), para distinguir los tres botones de WhatsApp.
  function ubicacionDe(el) {
    var lugar = el.closest('section, header, footer');
    return lugar ? (lugar.id || lugar.tagName.toLowerCase()) : 'desconocida';
  }

  document.addEventListener('click', function (e) {
    var whatsapp = e.target.closest('.js-whatsapp');
    if (whatsapp) {
      medir('clic_whatsapp', { ubicacion: ubicacionDe(whatsapp) });
      if (googleActivo && CFG.googleAds && CFG.googleAdsConversion) {
        gtag('event', 'conversion', { send_to: CFG.googleAds + '/' + CFG.googleAdsConversion });
      }
      return;
    }
    var correo = e.target.closest('a[href^="mailto:atencionalcliente@"]');
    if (correo) medir('clic_email', { ubicacion: ubicacionDe(correo) });
  });
  document.addEventListener('madypack:cotizacion-enviada', registrarCotizacion);

  /* --- Arranque ------------------------------------------------------------ */
  var guardada = leerEleccion();
  if (guardada === 'aceptado' || guardada === 'rechazado') {
    eleccion = guardada;
  } else {
    banner.hidden = false;
  }
  if (eleccion === 'aceptado') activarMedicion();

  // Si el envío llegó por la vía sin JavaScript (enviar.php con ?enviado=1), el mensaje ya está visible al cargar.
  var exito = document.getElementById('mp-success');
  if (exito && !exito.hidden) registrarCotizacion();
})();
