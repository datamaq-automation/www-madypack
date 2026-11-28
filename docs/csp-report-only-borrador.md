# Borrador: Content-Security-Policy en modo Report-Only (madypack.com.ar)

Estado: **borrador, no desplegado** (22/11/2026). No cambia código, vhost ni servidor. Lo decide el dueño
(cabeceras en producción). Es el paso 1 de la propuesta de `docs/verificacion-ciberdefensa.md` §4 (hallazgo 5.a
de `docs/fortalecimiento.md`).

## Por qué Report-Only primero

La CSP en modo Report-Only no bloquea nada: el navegador solo avisa en la consola de lo que bloquearía. Sirve
para inventariar qué carga el sitio antes de exigirlo. El sitio usa scripts en línea (ver abajo), así que la
política de partida tiene `'unsafe-inline'` en `script-src`. Eso la hace menos estricta; el paso 2 lo quita.

## Inventario que la política tiene que cubrir

Relevado en `frontend/` (22/11/2026). Cada dominio es un servicio que el sitio carga directo o a través de GTM:

| Servicio | Dominios | Dónde aparece |
|---|---|---|
| Google Tag Manager | `www.googletagmanager.com` | `medicion/medicion.js` (`gtm.js?id=`) |
| GA4 (gtag) | `www.googletagmanager.com` (`gtag/js?id=`), `www.google-analytics.com`, `*.google-analytics.com`, `*.analytics.google.com` | `medicion/medicion.js`; envío de datos |
| Google Ads | `googleads.g.doubleclick.net`, `www.google.com` (conversiones y `ccm`) | vía gtag/GTM; conversiones configuradas en `medicion-config.js` |
| Meta Pixel | `connect.facebook.net` (script), `www.facebook.com` (`/tr`) | `medicion/medicion.js` (`fbevents.js`) |
| Microsoft Clarity | `www.clarity.ms`, `*.clarity.ms` | vía GTM (tag del contenedor); no está en el repo |
| Cloudflare Turnstile | `challenges.cloudflare.com` (script, `frame-src`, API) | `index.html` (`turnstile/v0/api.js`), formulario |
| Cloudflare Web Analytics | `static.cloudflareinsights.com`, `cloudflareinsights.com` | lo inyecta Cloudflare al vuelo, no el repo (#179) |
| Google Maps (iframe) | `maps.google.com` | `index.html` (iframe de la fábrica, `loading="lazy"`) |

Scripts en línea que hoy existen en el HTML (por eso `'unsafe-inline'` en el paso 1):

- `frontend/index.html`: JSON-LD (`application/ld+json`, línea 39), bloque `<script>` de la línea 74, `importmap` (línea 90),
  bloque `<script type="module">` de la línea 611.
- `frontend/politica-de-privacidad.html`: un `<script>` en la línea 14.

Estilos en línea: `index.html` tiene 3 atributos `style="..."`, así que `style-src` lleva `'unsafe-inline'`.

## Política propuesta (Report-Only)

```
default-src 'self';
script-src 'self' 'unsafe-inline' https://www.googletagmanager.com https://connect.facebook.net https://challenges.cloudflare.com https://static.cloudflareinsights.com https://www.clarity.ms https://*.clarity.ms https://www.google.com;
connect-src 'self' https://www.googletagmanager.com https://www.google-analytics.com https://*.google-analytics.com https://*.analytics.google.com https://www.facebook.com https://connect.facebook.net https://googleads.g.doubleclick.net https://www.google.com https://*.clarity.ms https://cloudflareinsights.com https://challenges.cloudflare.com;
img-src 'self' data: https://www.googletagmanager.com https://www.google-analytics.com https://*.google-analytics.com https://www.facebook.com https://googleads.g.doubleclick.net https://www.google.com https://*.clarity.ms;
frame-src https://challenges.cloudflare.com https://maps.google.com https://www.google.com;
style-src 'self' 'unsafe-inline';
font-src 'self';
object-src 'none';
base-uri 'self';
form-action 'self';
frame-ancestors 'self'
```

Notas:

- `form-action 'self'`: el formulario envía a `/api/` del mismo origen. Los enlaces a WhatsApp (`api.whatsapp.com`) son
  enlaces `<a>`, no formularios, así que no los afecta.
- `frame-ancestors 'self'` coincide con `X-Frame-Options: SAMEORIGIN` del vhost (la cabecera de la CSP es la que manda
  en navegadores modernos; las dos quedan).
- Los dominios de medición son los que el repo carga o que sabemos que GTM inyecta. **Hay que confirmarlos en el
  navegador** (ver "Cómo se mide"): GTM puede cargar hosts que no están en el repo.
- Si se agregan tags nuevos (por ejemplo, otra conversión de Ads), hay que extender la política antes de pasar a modo bloqueo.

## Cómo se despliega (no en .htaccess)

`frontend/.htaccess` no se lee en producción (`AllowOverride None` en `deploy/vhost-produccion.conf.ejemplo`). La
cabecera va como `Header always set` en el bloque `<VirtualHost *:443>`, junto a las otras cabeceras de seguridad:

```apache
    # CSP en Report-Only: no bloquea, solo avisa en la consola. Pasar a Content-Security-Policy
    # cuando el Report-Only salga limpio en todos los flujos (ver docs/csp-report-only-borrador.md).
    Header always set Content-Security-Policy-Report-Only "default-src 'self'; script-src 'self' 'unsafe-inline' https://www.googletagmanager.com https://connect.facebook.net https://challenges.cloudflare.com https://static.cloudflareinsights.com https://www.clarity.ms https://*.clarity.ms https://www.google.com; connect-src 'self' https://www.googletagmanager.com https://www.google-analytics.com https://*.google-analytics.com https://*.analytics.google.com https://www.facebook.com https://connect.facebook.net https://googleads.g.doubleclick.net https://www.google.com https://*.clarity.ms https://cloudflareinsights.com https://challenges.cloudflare.com; img-src 'self' data: https://www.googletagmanager.com https://www.google-analytics.com https://*.google-analytics.com https://www.facebook.com https://googleads.g.doubleclick.net https://www.google.com https://*.clarity.ms; frame-src https://challenges.cloudflare.com https://maps.google.com https://www.google.com; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
```

Cambio de vhost en producción: requiere OK del dueño, respaldo del vhost y `httpd -t` antes de recargar. Rollback:
quitar esa línea y recargar. La plantilla `deploy/vhost-produccion.conf.ejemplo` ya trae la línea y su prueba
(`backend/tests/deploy/test_vhost_produccion.py`) la exige; falta aplicarla en el vhost real (DevOps, con OK del dueño).

## Cómo se mide antes de pasar a bloqueo

1. **Páginas**: abrir con la consola del navegador (ventana privada, sin extensiones) `/`, `/terminos-y-condiciones/`,
   `/contacto/`, `/quienes-somos/` y `/politica-de-privacidad.html`. Buscar avisos `Content Security Policy` y
   anotar cada directiva y host.
2. **Flujos**: (a) formulario de cotización completo, con Turnstile resuelto; (b) aviso de cookies: aceptar y
   rechazar; (c) mapa de la fábrica; (d) con bloqueadores de anuncios activos, por si cambia algo.
3. **Criterio para pasar a bloqueo**: ningún aviso en los flujos anteriores en dos navegadores distintos, ni con consentimiento
   aceptado ni rechazado. Los avisos que queden se corrigen agregando el host, o moviendo el script a un archivo.
4. **Reportes automáticos**: hoy no hay endpoint `report-uri`/`report-to`. Agregarlo es otra decisión (un servicio
   que recibe reportes con IP de visitantes; hay que mirar #19 y la política de privacidad antes).
5. **Paso 2 (bloqueo)**: `Content-Security-Policy` en lugar de `-Report-Only`, y sacar `'unsafe-inline'` de
   `script-src` moviendo los scripts en línea a archivos o usando hashes. Los hashes se rompen si el instalador
   reescribe el HTML (`__VERSION__`, `__TURNSTILE_SITEKEY__`), así que conviene mover los scripts a archivos.

## Pendientes y decisiones del dueño

- HSTS: se activa en Cloudflare (SSL/TLS → Edge Certificates), no en el vhost. Lo decide el dueño.
- Confirmar en navegador la lista de hosts de Clarity y de Ads (los inyecta GTM).
- Decidir si se agrega endpoint de reportes (ver punto 4 de "Cómo se mide").
- Cambiar el vhost de producción: OK del dueño y DevOps.
