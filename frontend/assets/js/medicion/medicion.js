/* Medición (GA4 y píxel de Meta) con consentimiento previo.
 * Lee la configuración de window.MP_MEDICION (assets/js/medicion-config.js).
 * Publica window.mpTrack(nombre, datos) mientras el formulario siga en index.html.
 * Nunca se mandan datos personales: los datos de cada evento son solo contadores y nombres de sección. */

const CLAVE_CONSENTIMIENTO = 'madypack-cookies';

const EVENTOS = {
  pedido: { ga: 'generate_lead', meta: 'Lead' },
  whatsapp: { ga: 'click_whatsapp', meta: 'Contact' },
  catalogo: { ga: 'file_download', meta: 'ViewContent' },
};

function leerConfig() {
  const cfg = window.MP_MEDICION || {};
  return {
    ga4: /^G-[A-Z0-9]+$/i.test(cfg.ga4 || '') ? cfg.ga4 : '',
    pixel: /^\d{6,20}$/.test(cfg.metaPixel || '') ? cfg.metaPixel : '',
    dominios: cfg.dominios || [],
  };
}

function sinWww(host) {
  return host.replace(/^www\./, '');
}

function leerConsentimiento() {
  try {
    return localStorage.getItem(CLAVE_CONSENTIMIENTO);
  } catch (e) {
    return null;
  }
}

function guardarConsentimiento(valor) {
  try {
    localStorage.setItem(CLAVE_CONSENTIMIENTO, valor);
  } catch (e) {
    /* sin almacenamiento, el aviso vuelve a aparecer en la próxima visita */
  }
}

function cargarEtiquetas(ga4, pixel) {
  if (ga4) {
    const g = document.createElement('script');
    g.async = true;
    g.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(ga4);
    document.head.appendChild(g);
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
    window.gtag('js', new Date());
    window.gtag('config', ga4);
  }
  if (pixel) {
    /* Código estándar del píxel de Meta */
    (function (f, b, e, v, n, t, s) {
      if (f.fbq) return;
      n = f.fbq = function () {
        n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments);
      };
      if (!f._fbq) f._fbq = n;
      n.push = n;
      n.loaded = true;
      n.version = '2.0';
      n.queue = [];
      t = b.createElement(e);
      t.async = true;
      t.src = v;
      s = b.getElementsByTagName(e)[0];
      s.parentNode.insertBefore(t, s);
    })(window, document, 'script', 'https://connect.facebook.net/en_US/fbevents.js');
    window.fbq('init', pixel);
    window.fbq('track', 'PageView');
  }
}

function iniciarAviso(banner, cargar, recargarSinMedicion) {
  const openWrap = document.querySelector('.js-consent-open-wrap');
  let cargado = false;

  function mostrar(si) {
    banner.hidden = !si;
    document.body.classList.toggle('has-consent-banner', si);
    if (si) document.documentElement.style.setProperty('--consent-h', banner.offsetHeight + 'px');
  }

  banner.addEventListener('click', function (e) {
    const b = e.target.closest('.js-consent');
    if (!b) return;
    const valor = b.dataset.consent === 'si' ? 'si' : 'no';
    guardarConsentimiento(valor);
    mostrar(false);
    if (valor === 'si') {
      cargado = cargar();
    } else if (cargado) {
      recargarSinMedicion(); /* si retira el consentimiento, se recarga sin medición */
    }
  });

  openWrap.hidden = false;
  document.querySelector('.js-consent-open').addEventListener('click', function () {
    mostrar(true);
    banner.querySelector('.js-consent').focus();
  });
  window.addEventListener('resize', function () {
    if (!banner.hidden) mostrar(true);
  });

  const elegido = leerConsentimiento();
  if (elegido === 'si') cargado = cargar();
  else if (elegido !== 'no') mostrar(true);
}

function iniciar() {
  const cfg = leerConfig();
  const host = sinWww(location.hostname);
  const enDominio = cfg.dominios.some((d) => sinWww(d) === host);
  const forzado = /[?&]probar-medicion=1\b/.test(location.search);
  const banner = document.getElementById('mp-consent');

  /* Sin medición configurada, o fuera de los dominios, no hay aviso ni etiquetas. */
  if (!(cfg.ga4 || cfg.pixel) || !(enDominio || forzado)) {
    window.mpTrack = function () {};
    return;
  }

  let cargado = false;
  function cargar() {
    if (cargado) return true;
    cargado = true;
    cargarEtiquetas(cfg.ga4, cfg.pixel);
    return true;
  }

  iniciarAviso(banner, cargar, function () {
    location.reload();
  });

  /* Un error de medición nunca llega al formulario: si falla, se registra y se sigue. */
  window.mpTrack = function (nombre, datos) {
    if (!cargado || !EVENTOS[nombre]) return;
    try {
      datos = datos || {};
      if (window.gtag && cfg.ga4) window.gtag('event', EVENTOS[nombre].ga, datos);
      if (window.fbq && cfg.pixel) window.fbq('track', EVENTOS[nombre].meta, datos);
    } catch (error) {
      if (forzado) console.warn('[medicion] no se pudo registrar', nombre, error);
    }
  };

  /* Clics a WhatsApp (todos los botones) y al catálogo */
  document.addEventListener('click', function (e) {
    const wa = e.target.closest('.js-whatsapp');
    if (wa) {
      const sec = wa.closest('section[id], header, aside, footer');
      const ubicacion = wa.classList.contains('mp-wa-float')
        ? 'flotante'
        : (sec && (sec.id || sec.tagName.toLowerCase())) || 'otro';
      window.mpTrack('whatsapp', { ubicacion: ubicacion });
    }
    const cat = e.target.closest('.js-catalog-pdf');
    if (cat) window.mpTrack('catalogo', { file_name: 'catalogo-madypack.pdf', content_name: 'Catálogo PDF' });
  });
}

iniciar();
