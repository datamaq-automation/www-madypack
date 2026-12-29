# Borrador: Content-Security-Policy en modo Report-Only (madypack.com.ar)

Estado: **borrador, no desplegado** (actualizado 29/11/2026 desde el código real de `frontend/`). No cambia código,
vhost ni servidor. Lo decide el dueño y lo aplica DevOps. Es el paso 1 de `docs/guias/verificacion-ciberdefensa.md` §4
(hallazgo 5.a de docs/fortalecimiento.md).

## Base y por qué no es la de madygraf

La CSP de madygraf (enforcing) sirve para un sitio sin terceros: `script-src 'self'`, `style-src 'self'`. Madypack
no puede copiarla tal cual: carga Google Tag Manager, GA4, Google Ads, Meta Pixel, Turnstile, Google Maps y, por
GTM, Microsoft Clarity. Por eso la política lista esos hosts y se mantiene en **Report-Only**: nada se bloquea
hasta que el informe de consola y los reportes queden limpios.

## Inventario real (código de `frontend/`, 29/11/2026)

**Scripts externos** (`<script src>` o carga dinámica en `assets/js/medicion/medicion.js`):

| Host | Motivo | Dónde |
|---|---|---|
| `'self'` | Scripts propios | `index.html`, `medicion-config.js`, `formulario-config.js`, `medicion/*.js` |
| `www.googletagmanager.com` | GTM (`gtm.js`) y gtag (`gtag/js`) | `medicion.js` líneas 59 y 65 |
| `connect.facebook.net` | Meta Pixel (`fbevents.js`) | `medicion.js` línea 89 |
| `challenges.cloudflare.com` | Turnstile (`api.js`) en el formulario | `index.html` línea 909 |
| `static.cloudflareinsights.com` | Cloudflare Web Analytics, lo inyecta Cloudflare | no está en el repo (#179) |
| `www.clarity.ms`, `*.clarity.ms` | Microsoft Clarity, vía tag de GTM | no está en el repo: confirmar en el navegador |

**Frames:** un solo iframe, el mapa de la fábrica (`maps.google.com/maps?...&output=embed`, `index.html` línea 683,
`loading="lazy"`). Turnstile también usa frame en `challenges.cloudflare.com`.

**Conexiones (`fetch`, beacons, `sendBeacon`):** las de GA4 (`*.google-analytics.com`, `*.analytics.google.com`),
Ads (`googleads.g.doubleclick.net`, `www.google.com` para conversiones), Meta (`www.facebook.com`), Turnstile
(`challenges.cloudflare.com`), Cloudflare (`cloudflareinsights.com`), Clarity (`*.clarity.ms`) y el formulario
(`'self'`, `/api/`).

**Imágenes:** `'self'` y `data:` (webp y svg propios). Los píxeles de Meta y de Ads pueden cargar imágenes
de `www.facebook.com` y de `google.com`/`doubleclick.net`.

**Fuentes:** solo `assets/fonts/inter-var-latin.woff2` propia. No hay Google Fonts: `font-src 'self'`.

**Enlaces de navegación (no los controla CSP):** WhatsApp (`api.whatsapp.com`), `share.google`, `madypack.com.ar`,
Cloudflare (política de privacidad). Son `<a href>`, no fetch ni formularios.

## Scripts y estilos en línea: cuántos y si se pueden hashear

Bloques ejecutables inline (hash calculado sobre el contenido tal como está en el repo, 29/11/2026):

| Archivo | Tipo | Bytes | sha256 (base64) | Notas |
|---|---|---|---|---|
| `index.html` línea 139, `404.html`, `politica-de-privacidad.html` | clásico (tema oscuro/claro) | 206 | `sha256-tGJmsfdo9H8VSoM2p3ASgIRa1FAQ1LtBwiywXyovleo=` | **mismo contenido en las tres páginas**: un solo hash cubre las tres |
| `index.html` línea 717 | `type="module"` | 16 750 | `sha256-TH18sdx9K96XxB9vOiC0KastAlYF/Oxm3lqiBH9riJk=` | estático, hasheable |
| `index.html` línea 155 | `importmap` | 349 | no estable | contiene `?v=__VERSION__` |

No ejecutables (CSP no aplica): dos bloques `application/ld+json` (`index.html`, líneas 39 y 73).

**Atributos `style=`:** 3 en `index.html` (líneas 277, 289, 325), con variables CSS `--l`, `--w`, `--h` calculadas
por tarjeta. Se pueden pasar a clases en `estilos.css`: hasta entonces van en `style-src-attr 'unsafe-inline'`.
La asignación desde JS (`documentElement.style.setProperty`, `medicion.js` línea 102) es CSSOM y no la bloquea CSP.

**Nonce:** no es viable. El sitio es estático, sin plantilla en servidor que genere un nonce por respuesta.
**Hash:** viable para los bloques estáticos. El `importmap` cambia en cada instalación porque `deploy/instalar.sh`
(líneas 268-276) reemplaza `__VERSION__` por los 12 caracteres del commit: su hash hay que calcularlo después de
ese reemplazo, en el instalador, o el importmap queda como violación conocida hasta entonces.

**Cuánto `'unsafe-inline'` es evitable:** en `script-src`, todo salvo el importmap y lo que GTM inyecte en el
contenedor (no visible en el repo). En `style-src`, nada: solo `style-src-attr` por los 3 atributos.

## Política propuesta (Report-Only)

```
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'sha256-tGJmsfdo9H8VSoM2p3ASgIRa1FAQ1LtBwiywXyovleo=' 'sha256-TH18sdx9K96XxB9vOiC0KastAlYF/Oxm3lqiBH9riJk=' https://www.googletagmanager.com https://connect.facebook.net https://challenges.cloudflare.com https://static.cloudflareinsights.com https://www.clarity.ms https://*.clarity.ms; connect-src 'self' https://www.googletagmanager.com https://*.google-analytics.com https://*.analytics.google.com https://googleads.g.doubleclick.net https://*.doubleclick.net https://www.google.com https://www.facebook.com https://connect.facebook.net https://challenges.cloudflare.com https://cloudflareinsights.com https://*.clarity.ms; img-src 'self' data: https://www.facebook.com https://www.google.com https://*.google-analytics.com https://googleads.g.doubleclick.net https://*.doubleclick.net https://www.googletagmanager.com https://*.clarity.ms; frame-src https://challenges.cloudflare.com https://maps.google.com https://www.google.com; style-src 'self'; style-src-attr 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
```

Justificación del punto clave: **sin `'unsafe-inline'` en `script-src`**. En Report-Only, eso hace que el informe
muestre cada script inline que no esté en la lista: el importmap (hasta que el instalador lo hashee) y lo que GTM
inyecte. Es el inventario que se busca. Con `'unsafe-inline'` el informe no mostraría nada.

Cambios respecto de la política del borrador anterior: se quitó `'unsafe-inline'` de `script-src` y de `style-src`
(queda solo `style-src-attr`), se agregaron los hashes de los bloques estáticos, `font-src 'self'`, `base-uri 'none'`
y `frame-ancestors 'none'` (base pedida; el vhost actual tiene `X-Frame-Options: SAMEORIGIN` y las dos conviven:
`frame-ancestors` manda en navegadores modernos).

## Antes de pasar a modo bloqueo

1. Revisar el informe de Report-Only (consola del navegador y endpoint de reportes) en el sitio real, con consentimiento
   aceptado y rechazado, y con el formulario enviado y con error.
2. Confirmar en el navegador los hosts de Clarity, Cloudflare Web Analytics y los de Ads (`google.com`,
   `doubleclick.net`): GTM puede cargar hosts que no están en el repo.
3. Resolver el importmap: hash calculado en `deploy/instalar.sh` después del reemplazo de `__VERSION__`.
4. Mover los 3 `style=` a clases y quitar `style-src-attr`.
5. Confirmar `frame-ancestors`: si el sitio no se embebe en ningún lado, `'none'` queda; si alguien lo embebe, `'self'`.

Cualquier tag nuevo (otra conversión, otro píxel) exige extender la política antes de pasar a bloqueo.

## Resultados en vivo (29/11/2026, Report-Only ya activo)

Medido con Chrome headless (`DevTools Protocol`, sin formularios enviados, sin aceptar consentimiento), leyendo las
violaciones de consola en cada página:

| Página | Violaciones de Report-Only | Bloque | Directiva |
|---|---|---|---|
| `/` | 1 | `<script type="importmap">` (línea 90 del HTML servido) | `script-src` |
| `/index.html#cotizar` | 1 | el mismo importmap | `script-src` |
| `/politica-de-privacidad.html` | 0 | — | — |
| `/pagina-que-no-existe-123` (404) | 0 | — | — |

- El bloque `<script>` del tema (206 bytes, `sha256-tGJm…`) **no viola**: el hash coincide.
- El módulo inline de la portada (16 750 bytes, `sha256-TH18…`) **no viola**: el hash coincide.
- Los `style=` de la portada no generan violación (los cubre `style-src-attr 'unsafe-inline'`).
- Cloudflare inyecta `email-decode.min.js` desde `/cdn-cgi/` (mismo origen: lo cubre `'self'`).
- El importmap del release servido hoy tiene hash `sha256-gzWnQcXGO1EwdfuaznNKxXkBhwaetXLQiQhgz8EUcQ4=` (versión
  `4573738c21fb`). **Cambia en cada release**: no sirve como valor fijo.

**Límites de la medición:** no se envió el formulario ni se probó el camino con Turnstile ni el de error. La
violación de un tag que GTM inyecte después de aceptar el consentimiento no aparece sin aceptar: hay que repetir
la medición con consentimiento aceptado.

## Ajustes propuestos a la cadena

| Opción | Qué hace | Ventajas | Desventajas |
|---|---|---|---|
| A. Hash del importmap en el instalador (**recomendada**) | `deploy/instalar.sh` calcula `sha256` del importmap después de reemplazar `__VERSION__` y lo agrega a `script-src` del vhost | Sin `'unsafe-inline'`; el hash es exacto por release; el informe queda limpio | Cambio en el instalador y en el vhost: lo hace DevOps con OK del dueño |
| B. `'unsafe-inline'` en `script-src` | Permite el importmap sin hash | Cero trabajo ahora | El informe deja de mostrar inline; es lo que se quería evitar |
| C. Mover el importmap a un archivo | No es posible: el importmap es un bloque inline del HTML | — | — |
| D. Nonce | Requiere plantilla por respuesta | — | No viable: sitio estático |

**Recomendación:** A. Mientras no esté el instalador, el importmap queda como violación conocida y documentada;
no es un bloqueo ni un problema de seguridad en modo Report-Only.

Cadena: sin cambios por ahora. Al pasar a modo bloqueo, la línea `script-src` lleva el hash del importmap del release
que se instale (opción A), más los dos hashes ya listados.

## La política viaja con cada versión (#50, 29/12/2026)

`scripts/preparar-release.sh` calcula, después de todos los reemplazos de HTML, el hash de cada script en línea
(`src.infrastructure.cli.csp_importmap`, en `csp-importmap.txt`) y arma `csp-politica.txt`: la política de
`deploy/csp-report-only.tmpl` con esos hashes. Los dos archivos quedan en la raíz de la versión, fuera de `public/`.

El vhost (`deploy/vhost-produccion.conf.ejemplo`) la lee en cada pedido por el enlace `current/`:

- La cabecera cambia en el mismo momento que la página. Vale también para la vuelta atrás automática y para `--revertir`, y
  no hay que recargar Apache.
- Si el archivo falta (versiones anteriores a este cambio), está vacío o no es un único renglón limpio, sale una política de
  respaldo, siempre de solo informe: no bloquea los scripts de una versión vieja.
- Excepción: si el archivo existe pero Apache no lo puede leer, la cabecera sale vacía y queda el error AH02557 en el registro.
  El instalador lo deja en 644, y `--csp-obligatoria` detecta la cabecera vacía.
- `preparar-release.sh` valida el archivo y corta antes de activar. No se edita a mano en el servidor.

Lo prueba `tests/deploy/test_csp_politica.py`, con un Apache real si está instalado. En el servidor todavía no se aplicó:
es un cambio de vhost y lo decide el dueño.

**Antes de pasar a obligatoria:**

1. La versión activa, y la anterior a la que se volvería, traen `csp-politica.txt`.
2. El vhost lee ese archivo en solo informe, y `scripts/verificar-sitio.sh` da `ok` en «CSP y scripts en línea» después de una
   versión nueva.
3. En el servidor, la cabecera es igual a `current/csp-politica.txt` (desde afuera solo se comparan los hashes con la portada), y
   el archivo es legible para Apache y no lo puede escribir el usuario del servicio.
4. Los informes del navegador salen limpios con la medición activa.
5. `MADY_CSP_CONF` no está definida en `instalar.env`.
6. Recién ahí, en la línea del archivo (no en la de respaldo) se cambia el nombre de la cabecera a
   `Content-Security-Policy`, y la verificación posterior del workflow suma `--csp-obligatoria`. Vuelta atrás: el nombre
   anterior y recargar.
