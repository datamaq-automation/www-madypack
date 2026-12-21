# Verificación de ciberdefensa del formulario (13/11/2026)

Alcance: solo lectura del código y los tests de `develop` (3218100). **Actualizado el 20/11/2026** (sección 3, sobre `main` en 4573738):
`main` es la rama de trabajo y `develop` está congelada desde el 16/11. `POST /api/cotizaciones` es lo único que
escribe datos. No se tocó el servidor; lo que dependa de él figura en "Lista para DevOps".

## 1. Antirrobots del backend: cubierto

Orden en `RegistrarCotizacion.ejecutar` (`application/registrar_cotizacion.py`):

| Control | Qué hace el servidor | Tests |
|---|---|---|
| Honeypot: campo `web` | Si trae texto, responde `200 ok` silencioso, sin guardar ni mandar mail. | `test_honeypot_*` (caso de uso y ruta) |
| Tiempo mínimo: campo `t` (ms) | `0 < t < TIEMPO_MINIMO_MS` (3000) responde silencioso. Con JavaScript (`Accept: application/json`) un `t` ausente o 0 también. | `test_envio_demasiado_rapido_*`, `test_camino_con_javascript_*` |
| `Sec-Fetch-Site: cross-site` | 403 (JSON) o redirección; sin cabecera no bloquea. | `test_rutas.py` |
| Cuerpo | 64 KB, 60 campos, 16 KB por parte (`endurecimiento.py`). | `test_endurecimiento.py` |

Huecos, de menor a mayor:
- El camino sin JavaScript no exige `t` (a propósito: P7). Un bot que no manda `t` evita el control de tiempo
  si manda `Accept` distinto de JSON. El límite por hora lo sigue frenando.
- `t` y `web` los manda el cliente: frenan bots genéricos, no uno dirigido. Eso solo lo cierra un desafío
  (Turnstile, punto 5).

## 2. Límite de envíos: existe

`registrar_intento_y_contar` (SQLite, tabla `intentos`, `BEGIN IMMEDIATE`) cuenta por IP. Tope `LIMITE_ENVIOS_HORA`
(5) en ventana de 1 h; el 6.º recibe 429 con `Retry-After`. La clave es el hash de la IP (IPv6 agrupada por /64,
`domain/limite_ip.py`); no se guarda la IP. Las marcas vencidas se purgan en cada intento.

**Proxy (`adapters/api/ip_cliente.py`).** Lee `X-Forwarded-For` de derecha a izquierda y solo si la conexión
directa es un proxy de confianza (`PROXIES_CONFIABLES`, por defecto `127.0.0.1,::1`). Un encabezado malformado se
ignora. El vhost de producción pasa por `ProxyPass` a 127.0.0.1:8001 con remoteip de Apache.

**Punto crítico a verificar en el servidor:** `CONFIAR_PROXY` vale `false` por defecto. Si producción no lo tiene
en `true`, todos los visitantes llegan como `127.0.0.1` y comparten **un único** límite de 5 envíos por hora en
todo el sitio (y un atacante lo agota para todos). Verificar el valor sin mostrar secretos (lista para DevOps).

Huecos: no hay tope global (un atacante con muchas IPs distintas no se frena), y los 5 por hora aplican también
detrás de un NAT compartido. Diseño mínimo si se decide agregarlo (no implementado): un segundo contador sobre
la misma tabla `intentos` con clave fija (`"*"`), tope `LIMITE_ENVIOS_HORA_GLOBAL` (sugerido 60, 0 = apagado),
mismo 429. Reversible poniendo la variable en 0; no guarda nada nuevo.

## 3. Registro de rechazos: faltaba, agregado

Antes, honeypot, tiempo y 429 no se contaban en ningún lado. Hoy está en `main` (ya no hay rama pendiente): la tabla
`rechazos(dia, motivo, cantidad)` guarda solo conteos por día de negocio y motivo, sin IP, hash ni contenido. El
export diario va en **v6** (`docs/referencia/export-cotizaciones.md`): `rechazos_robots` trae `honeypot`, `rapido`, `limite`,
`minimo`, `verificacion` y `verificacion_no_disponible`. Cambio aditivo; un lector tolerante ignora los motivos que no
conoce. Un fallo al contar no afecta la respuesta al visitante.

## 4. Cabeceras de seguridad

Las pone Apache (`frontend/.htaccess`, `deploy/vhost-produccion.conf.ejemplo`), no el backend (decisión
documentada en `endurecimiento.py`); el backend solo agrega `Cache-Control: no-store` en `/api`.

| Cabecera | Estado |
|---|---|
| `X-Content-Type-Options: nosniff` | Presente |
| `Referrer-Policy: strict-origin-when-cross-origin` | Presente |
| `X-Frame-Options: SAMEORIGIN` | Presente |
| `Permissions-Policy` (cámara, micrófono, geolocalización) | Presente |
| `Content-Security-Policy` | **Falta** (hallazgo 5.a de `docs/fortalecimiento.md`) |
| `Strict-Transport-Security` | No figura en los ejemplos del repo; **no verificado** en el servidor |

**Dónde va cada una (nota del 22/11/2026):**
- **HSTS** se activa en Cloudflare (SSL/TLS → Edge Certificates), no en el vhost. Lo decide el dueño.
- **CSP en Report-Only** irá como `Header always set` en el bloque `<VirtualHost *:443>` de
  `deploy/vhost-produccion.conf.ejemplo`, junto a las otras cabeceras. Nunca en `frontend/.htaccess`, porque
  `AllowOverride None` hace que ese archivo no se lea en producción.
- Ninguna de las dos está en el vhost todavía: no se agregan hasta tener el OK del dueño.

La CSP no se puede cerrar del todo: `index.html` tiene scripts en línea (JSON-LD, un bloque en la línea 74 y otro
en la 607) y mide con Google Tag Manager, Meta y un iframe de Google Maps. Propuesta en dos pasos, y la primera
va sin riesgo:

1. `Content-Security-Policy-Report-Only` (no bloquea nada; los avisos se ven en la consola del navegador):

```
default-src 'self';
script-src 'self' 'unsafe-inline' https://www.googletagmanager.com https://connect.facebook.net https://challenges.cloudflare.com;
connect-src 'self' https://www.google-analytics.com https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com https://www.facebook.com https://connect.facebook.net https://googleads.g.doubleclick.net https://www.google.com;
img-src 'self' data: https://www.google-analytics.com https://www.googletagmanager.com https://www.facebook.com https://googleads.g.doubleclick.net https://www.google.com;
frame-src https://challenges.cloudflare.com https://maps.google.com https://www.google.com;
style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'
```

   `challenges.cloudflare.com` ya está en `script-src` y `frame-src` para Turnstile (#133). La lista de dominios
   de medición hay que confirmarla con el navegador (consola) antes de pasar al paso 2.
2. Pasar a `Content-Security-Policy` solo cuando el Report-Only salga limpio, y sacar `'unsafe-inline'` de
   `script-src` moviendo los scripts a archivos o usando hashes.

Es un cambio de cabeceras en producción: decide el dueño. No se agrega al repo hasta tener su OK.

## 5. Turnstile (#133): qué falta en el backend (solo diseño)

#133 solo cambia el frontend: carga el widget y manda `cf-turnstile-response`. Hoy el backend ignora ese campo,
así que **activarlo sin backend no protege nada**. Para validarlo:

1. **Config:** `TURNSTILE_SECRET` (`SecretStr`, opcional; vacío = apagado, como `XUBIO_API_*`) y
   `TURNSTILE_TIMEOUT_SEG` (3). También en `deploy/staging.env.ejemplo`. La clave secreta la carga el dueño en el
   servidor; no se pasa por mensajes.
2. **Puerto y adaptador:** `VerificadorHumano.verificar(token, ip) -> "valido" | "invalido" | "no_disponible"`;
   adaptador con `urllib` a `POST https://challenges.cloudflare.com/turnstile/v0/siteverify` (`secret`,
   `response`, `remoteip`). Sin la clave, un verificador que acepta todo.
3. **Caso de uso:** después del honeypot y el tiempo, antes de contar el intento. Token ausente o inválido →
   422 con `errores: ["verificacion"]` (el frontend ya muestra un mensaje) y motivo `verificacion` en el contador
   de rechazos (sumar a `MOTIVOS_RECHAZO`, v5 del export).
4. **Decisiones del dueño:** (a) si Cloudflare no responde, ¿se deja pasar (recomendado: una cotización perdida
   cuesta más, y quedan honeypot, tiempo y límite) o se rechaza?; (b) el camino sin JavaScript no puede resolver
   el desafío: ¿se rechaza, o se acepta con un tope más bajo?; (c) el token se envía a Cloudflare junto con la IP:
   hay que reflejarlo en la política de privacidad (#133 ya toca esa página) y en el aviso de datos.
5. **CSP:** ya prevista en el punto 4.

Tamaño estimado: unas 150 líneas con tests, en un PR aparte, para después de la decisión del dueño.

## Lista para DevOps (cada punto requiere OK del dueño)

1. Leer (sin mostrar secretos) si `CONFIAR_PROXY=true` y `PROXIES_CONFIABLES` en producción; si no, corregirlo.
2. Cabecera `Content-Security-Policy-Report-Only` del punto 4 en el vhost de producción y staging.
3. Comprobar si el vhost envía `Strict-Transport-Security` (`curl -4 -sI https://madypack.com.ar`).
4. Después del merge del contador: desplegar el export v4 (el instalado es v1) y avisar a parte-diario.
5. Más adelante, si el dueño activa Turnstile: cargar `TURNSTILE_SECRET` en el servidor.
