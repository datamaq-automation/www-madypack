/* Medición (GA4, píxel de Meta, Google Ads y Google Tag Manager) con consentimiento previo.
 * Lee la configuración de window.MP_MEDICION (assets/js/medicion-config.js).
 * Publica window.mpTrack(nombre, datos) mientras el formulario siga en index.html.
 * Nunca se mandan datos personales: los datos de cada evento son solo contadores y nombres de sección.
 * Cada etiqueta se carga solo si tiene un ID válido en la configuración.
 * Las decisiones (qué medir, si hay consentimiento) están en consentimiento.js, con pruebas en Node. */

import {
  CLAVE_CONSENTIMIENTO,
  configValida,
  motivoSinEnvio,
  motivoSinMedicion,
  consentActualizado,
  consentPorDefecto,
  debeMedir,
  decisionGuardada,
  valorDelBoton,
} from './consentimiento.js';
import { camposDeConversion, datosDePedido, datosParaGtm } from './valor.js';
import { crearDepuracion } from './depuracion.js';

const EVENTOS = {
  pedido: { ga: 'generate_lead', meta: 'Lead', ads: 'formulario' },
  whatsapp: { ga: 'click_whatsapp', meta: 'Contact', ads: 'whatsapp' },
  catalogo: { ga: 'file_download', meta: 'ViewContent' },
  /* Solo GA4 y dataLayer: no son conversiones, así que no van a Meta ni a Ads. */
  form_submit_attempt: { ga: 'form_submit_attempt' },
  generate_lead_error: { ga: 'generate_lead_error' },
};

function leerConsentimiento() {
  try {
    return localStorage.getItem(CLAVE_CONSENTIMIENTO);
  } catch {
    return null;
  }
}

function guardarConsentimiento(valor) {
  try {
    localStorage.setItem(CLAVE_CONSENTIMIENTO, valor);
  } catch {
    /* sin almacenamiento, el aviso vuelve a aparecer en la próxima visita */
  }
}

/* Stub de gtag sobre el dataLayer. Solo se crea al cargar, nunca antes del consentimiento. */
function prepararGoogle() {
  window.dataLayer = window.dataLayer || [];
  if (!window.gtag) {
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
  }
}

function cargarEtiquetas(cfg) {
  if (cfg.gtm) {
    /* Contenedor de Tag Manager: se carga después del consentimiento, igual que el resto */
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ 'gtm.start': new Date().getTime(), event: 'gtm.js' });
    const t = document.createElement('script');
    t.async = true;
    t.src = 'https://www.googletagmanager.com/gtm.js?id=' + encodeURIComponent(cfg.gtm);
    document.head.appendChild(t);
  }
  if (cfg.ga4 || cfg.ads) {
    const g = document.createElement('script');
    g.async = true;
    g.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(cfg.ga4 || cfg.ads);
    document.head.appendChild(g);
    prepararGoogle();
    window.gtag('js', new Date());
    if (cfg.ga4) window.gtag('config', cfg.ga4);
    if (cfg.ads) window.gtag('config', cfg.ads);
  }
  if (cfg.pixel) {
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
    window.fbq('init', cfg.pixel);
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
    const valor = valorDelBoton(b.dataset.consent);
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

  const decision = decisionGuardada(leerConsentimiento());
  if (decision === 'cargar') cargado = cargar();
  else if (decision === 'mostrar_aviso') mostrar(true);
}

function iniciar() {
  const cfg = configValida(window.MP_MEDICION);
  let almacen;
  try {
    almacen = localStorage;
  } catch {
    almacen = undefined; /* sin almacenamiento: la depuración queda activa solo con ?probar-medicion=1 */
  }
  /* Depuración controlada: solo con ?probar-medicion=1 o mp-debug=1 en localStorage. Ver depuracion.js. */
  const depurar = crearDepuracion({ busqueda: location.search, almacen: almacen, consola: console });
  window.mpDebug = depurar;
  const banner = document.getElementById('mp-consent');

  /* Sin medición configurada, o fuera de los dominios, no hay aviso ni etiquetas. */
  if (!debeMedir(cfg, location.hostname, location.search)) {
    depurar('sin_medicion', { motivo: motivoSinMedicion(cfg, location.hostname, location.search) || 'motivo desconocido' });
    window.mpTrack = function () {};
    return;
  }

  let cargado = false;
  function cargar() {
    if (cargado) return true;
    cargado = true;
    /* Consent Mode v2: denegado por defecto y concedido en la misma llamada, antes de inyectar scripts. */
    if (cfg.ga4 || cfg.ads || cfg.gtm) {
      prepararGoogle();
      window.gtag('consent', 'default', consentPorDefecto());
      window.gtag('consent', 'update', consentActualizado('si'));
    }
    cargarEtiquetas(cfg);
    return true;
  }

  /* Cada destino va en su propio try: si uno falla (un bloqueador, una etiqueta rota), los demás igual reciben
   * el evento. La medición nunca llega al formulario. Se define antes de iniciarAviso: si una etiqueta falla al
   * cargar, el formulario igual puede registrar el pedido. */
  function enviarA(destino, nombre, paso) {
    try {
      paso();
    } catch {
      depurar('error', { evento: nombre, motivo: 'falló el destino ' + destino });
    }
  }

  window.mpTrack = function (nombre, datos) {
    const motivo = motivoSinEnvio({ cargado: cargado, nombreEvento: nombre, conocido: Boolean(EVENTOS[nombre]) });
    if (motivo) depurar('no_envia', { evento: nombre, motivo: motivo });
    if (!cargado || !EVENTOS[nombre]) return;
    try {
      datos = datos || {};
      /* Pedido: transaction_id siempre; value y currency solo si el servidor dio un valor (SPEC 09). */
      if (nombre === 'pedido') datos = datosDePedido(datos);
      /* Envío directo a GA4, Meta y Ads. Con envioDirecto en false, lo cuenta GTM (evita el conteo doble). */
      enviarA('ga4', nombre, () => {
        if (cfg.envioDirecto && window.gtag && cfg.ga4) window.gtag('event', EVENTOS[nombre].ga, datos);
      });
      enviarA('meta', nombre, () => {
        if (cfg.envioDirecto && window.fbq && cfg.pixel && EVENTOS[nombre].meta) window.fbq('track', EVENTOS[nombre].meta, datos);
      });
      enviarA('ads', nombre, () => {
        const etiqueta = EVENTOS[nombre].ads && cfg.adsConversion && cfg.adsConversion[EVENTOS[nombre].ads];
        const extra = nombre === 'pedido' ? camposDeConversion(datos) : {};
        if (cfg.envioDirecto && window.gtag && cfg.ads && etiqueta) window.gtag('event', 'conversion', Object.assign({ send_to: cfg.ads + '/' + etiqueta }, extra));
      });
      /* Con GTM, el mismo evento va al dataLayer (solo campos de datosParaGtm) para que los activadores lo vean. */
      enviarA('dataLayer', nombre, () => {
        const paraGtm = datosParaGtm(datos);
        if (cfg.gtm && window.dataLayer) {
          window.dataLayer.push(Object.assign({ event: EVENTOS[nombre].ga }, paraGtm));
          depurar('dataLayer', { evento: EVENTOS[nombre].ga, campos: Object.keys(paraGtm) });
        } else {
          depurar('sin_datalayer', { evento: nombre, motivo: 'no hay GTM configurado o no cargó' });
        }
      });
    } catch {
      depurar('error', { evento: nombre, motivo: 'excepción al registrar (sin detalle)' });
    }
  };

  iniciarAviso(banner, cargar, function () {
    location.reload();
  });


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
