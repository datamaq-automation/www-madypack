# Contrato de API: formulario de cotización

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Documento de análisis del frontend (`frontend/`) y del formulario PHP que lo procesaba antes
(retirado del repo; queda en el historial de git). Describe lo que el backend FastAPI tiene que
cumplir para que el frontend siga funcionando sin cambios de comportamiento, y propone la
arquitectura.

Fuentes revisadas en su momento: `frontend/index.html` (formulario y JS), el `enviar.php` de
entonces, `frontend/.htaccess`, `frontend/LEEME.md`, `frontend/politica-de-privacidad.html`.

---

## 0. Estado de la implementación

El backend está implementado en `backend/` con tests (ver `README.md`). Este documento describe el
contrato y registra qué está decidido por el dueño y qué son supuestos.

### 0.1 Decidido por el dueño

| Pregunta | Decisión | Dónde se aplica |
|---|---|---|
| **P5** Correo | SMTP autenticado con una casilla institucional dedicada. Se descarta `mail()`. | `adapters/correo/smtp.py`, variables `SMTP_*` |
| **P12** Serving | Opción A: Apache sirve `frontend/` estático y hace proxy de `/api/` a FastAPI en `127.0.0.1`. `SERVIR_FRONTEND` queda en false en producción. | `README.md`, `infrastructure/config.py` |
| **P5** Remitente y usuario SMTP | `cotizacion@madypack.com.ar` (casilla existente). Las respuestas del cliente llegan a esa misma casilla. | `MAIL_REMITENTE`, `SMTP_USUARIO`, `MAIL_RESPUESTAS` |
| **P5** Destino de los mails | Provisorio: `contacto@madypack.com.ar`, como hoy en el PHP. Pregunta abierta. | `MAIL_DESTINO` |
| **P5** Servidor SMTP | `SMTP_HOST=<host-del-servidor>`, puerto 587, STARTTLS. El certificado es `CN=<host-del-servidor>` (Let's Encrypt), no `mail.madypack.com.ar`. La verificación TLS compara ese nombre con el host, así que no se cambió. IP <ip-del-servidor>. | `SMTP_HOST`, `SMTP_PUERTO` |
| **P14** URL de producción | `https://madypack.com.ar/`. Aplicado en `frontend/` (canonical, og:url, datos estructurados y sitemap) en el commit `518b56d`. | `frontend/` |

Abierto tras P14: `frontend/robots.txt` tiene `Disallow: /` y `frontend/.htaccess` envía `X-Robots-Tag: noindex, nofollow`. Hay que decidir ambos antes de publicar en madypack.com.ar, porque bloquean la indexación.

### 0.2 Supuestos, pendientes de confirmación del dueño

Todos son configurables por variable de entorno. Cambiarlos requiere confirmación del dueño.

| Pregunta | Supuesto implementado | Configuración |
|---|---|---|
| P1, P3 Precios y catálogo | Sin precios. El catálogo de medidas, manijas, papeles y logos vive una sola vez en el backend y se valida contra él. Se expone en `GET /api/medidas`. El HTML no cambia todavía. | `domain/catalogo.py` |
| P2 Cantidad | Obligatoria; cada línea entre 1 y 10.000.000 y el **total del pedido, mínimo 1.000 unidades, sin excepciones** (decisión del dueño, 13/11/2026). | `domain/cotizacion.py` |
| P6 Almacenamiento | SQLite es la base de clientes. El CSV de hoy no se mantiene. Exportación a planilla: pendiente. | `RUTA_BASE_DATOS` |
| P7 Camino sin JavaScript | Se mantiene: un POST sin `Accept: application/json` responde `303` a `/index.html?enviado=1#cotizar` o `?error=1#cotizar`. | `adapters/api/rutas.py` |
| P8 Valores fuera de lista | Responden `422` con el campo en `errores`. | `domain/cotizacion.py` |
| P9 Antispam sin captcha | Honeypot `web`, tiempo mínimo `t` (3000 ms), límite de 5 envíos por hora por IP con hash HMAC. | `RegistrarCotizacion` |
| P10 Retención | Campo `retencion_hasta` preparado, sin política ni borrado automático. | `adapters/persistencia/sqlite.py` |
| P11 Consentimiento | El backend guarda lo que llega (Sí/No por persona, fecha y versión del texto). **No se cambió** la casilla premarcada de `frontend/`. | Tabla `cotizaciones` |
| P13 Datos de contacto | Vienen de configuración (`MAIL_*`, `SMTP_*`). | `.env.example` |
| P15 Razón social y CUIT | Sin cambios. Siguen como placeholders en la política de privacidad. | Pendiente |

### 0.3 Desviaciones respecto del texto original

- **Idempotencia y mail pendiente (corrige el defecto del PHP).** Un reintento no duplica la fila.
  Si el mail a MadyPack falla, la respuesta es `500`, la cotización queda con `estado_mail='pendiente'`
  y un reintento reenvía solo el mail. La clave es el encabezado `Idempotency-Key` (opcional, 8 a
  128 caracteres) o, si no viene, una huella del contenido dentro de una ventana de
  `IDEMPOTENCIA_VENTANA_SEG` segundos (600 por defecto).
- **Con `MAIL_HABILITADO=false`** la cotización se guarda y la respuesta es `200` con `{"ok": true, …}` (§4.1). El mail
  queda `pendiente` y el log lo registra. No se trata como error.
- **`CONFIAR_PROXY`**: detrás de Apache, se lee la IP real de `X-Forwarded-For` (el último valor, el
  que agrega el proxy). Sin esta opción la cabecera se ignora, para que nadie eluda el límite.
- **`GET /api/cotizaciones`** responde `303` a `/index.html#cotizar`.
- **`GET /api/whatsapp`** responde `302` al enlace de WhatsApp con el mensaje predefinido. El texto
  está una sola vez en `application/mensajes.py` (`WHATSAPP_MENSAJE`); el mail de confirmación usa el
  mismo. El botón del sitio apunta a esta ruta, no al enlace directo.
- **Logs** sin datos personales: solo se registran identificadores y estados.
- **IP** guardada solo como HMAC-SHA256 con `SECRETO_IP`.

Estado del frontend: `frontend/index.html` envía a `/api/cotizaciones`.

### 0.4 Flujo de ramas y despliegue

- `develop` → staging (futuro). `main` → producción (futuro, sin diseño todavía).
- `GET /api/health` responde `{"estado": "ok", "commit": "<hash>"}`. El hash sale de la variable `COMMIT`
  La ruta de salud anterior (con «salud» en el nombre) se retiró en la release 2026-12-16: no hay alias.
  o del archivo `VERSION` del paquete; si falta, `desconocida`. No expone rutas ni versiones de librerías.
- El despliegue está en `deploy/` como borrador para DevOps (ver `deploy/LEEME.md`). Nada se aplica en ningún servidor.

### 0.5 Segunda tanda: staging real y dos workers

- Staging: puerto 8002, dos workers (`--workers 2`), SQLite en `/var/lib/madypack-staging/`.
- El límite de 5 envíos por hora y la idempotencia viven en SQLite, no en memoria. El conteo es atómico
  (`BEGIN IMMEDIATE`), así que varios workers no lo rompen.
- `CONFIAR_PROXY=true`: Apache detrás de Cloudflare con remoteip. Se lee la IP real de `X-Forwarded-For`.
- Los archivos de ejemplo del servidor (`deploy/staging.env.ejemplo`, `deploy/instalar.env.ejemplo`)
  están sincronizados con la configuración por una prueba (`backend/tests/deploy/test_config_staging.py`).

## 1. Resumen

- El formulario hace `POST` a `/api/cotizaciones` con `fetch` y `FormData` (`multipart/form-data`),
  con cabecera `Accept: application/json`.
- El backend nuevo expone un único endpoint: `POST /api/cotizaciones`.
- Por cada envío válido hace tres cosas: mail a MadyPack, mail de confirmación al cliente y una
  fila en la base de clientes (hoy `datos/cotizaciones.csv`).
- No hay precios ni catálogo dinámico: todo está escrito a mano en el HTML y en el PHP (ver §10).

## 2. Endpoint

| Método | Ruta | Entrada | Salida |
|---|---|---|---|
| `POST` | `/api/cotizaciones` | `multipart/form-data` (campos de §3) | JSON `{"ok", "valor_estimado", "id_transaccion"}` en éxito (§4.1) |
| `GET` | `/api/cotizaciones` | — | `303` a `/index.html#cotizar` |

`/api/cotizaciones` es el único endpoint del formulario. La ruta `/enviar.php` (alias de compatibilidad
con el `action` del formulario PHP anterior, decisión del Issue #2) se retiró del backend y de las
plantillas de vhost: el PHP es legado y no vive en `main` ni en `develop`. Apache hace ProxyPass solo de
`/api/` (ver `deploy/vhost-produccion.conf.ejemplo`).

El PHP también tenía un camino sin JavaScript (ver §4.3), que se mantiene (P7).

## 3. Campos del formulario

Los nombres son exactamente los del HTML (`name=`). Límites y reglas según el frontend (JS/HTML)
y el PHP. Donde no coinciden, se indica.

| Campo (`name`) | Tipo HTML | Obligatorio | Límite | Regla | Valores válidos | Columna en la base |
|---|---|---|---|---|---|---|
| `nombre` | text | **sí** (JS y PHP) | 120 | no vacío tras `trim` | texto libre | Nombre y apellido |
| `empresa` | text | no | 120 | — | texto libre | Empresa |
| `email` | email | **sí** | 160 | `FILTER_VALIDATE_EMAIL` | email | Email |
| `celular` | tel | no | 40 | si se completa, ≥ 8 dígitos | texto libre | Celular |
| `bolsas[i][papel]` | select | no | 20 | debe estar en la lista | `Kraft marrón`, `Kraft blanco` | Pedido |
| `bolsas[i][manija]` | select | no | 20 | debe estar en la lista | `Con manija`, `Sin manija` | Pedido |
| `bolsas[i][medida]` | select | no | 60 | debe estar en la lista | 10 medidas (abajo) | Pedido |
| `bolsas[i][logo]` | select | no | 20 | debe estar en la lista | `Sin logo`, `Con logo` | Pedido |
| `bolsas[i][cantidad]` | number | **sí en cada línea con datos** | — | entero de 1 a 10.000.000 | entero | Pedido |
| `mensaje` | textarea | no | 1000 | se respetan saltos de línea; más de una línea vacía seguida se reduce a una | texto libre | Comentarios |
| `novedades` | checkbox | no | — | `Sí` si viene; si no, `No` | `Sí` / ausente | Acepta promociones |
| `web` | text (honeypot) | no, **debe venir vacío** | — | ver §5 | — | — |
| `t` | hidden | no | — | milisegundos desde que cargó la página | entero ≥ 0 | — (solo antispam) |

`i` va de 0 a 9, una por cada tipo de bolsa. Una línea totalmente vacía se ignora; sin ninguna línea
el error es `pedido`. Los errores de una línea se informan con su `name`, por ejemplo `bolsas[1][cantidad]`.

Medidas válidas de `medida` (deben coincidir en el HTML y en el backend):
`12,5 x 8 x 19 cm`, `12,5 x 8 x 26 cm`, `12,5 x 8 x 41 cm`, `16 x 10 x 24 cm`, `22 x 10 x 30 cm`,
`22 x 10 x 41 cm`, `26 x 12 x 36 cm`, `28 x 16 x 38 cm`, `30 x 12 x 32 cm`, `30 x 12 x 41 cm`.

Notas de comportamiento actual:

- Un valor fuera de la lista en `bolsas[i][papel|manija|medida|logo]` responde 422 con el campo. Es más
  estricto que el PHP anterior, que lo vaciaba y seguía: el formulario solo manda valores del catálogo.
- **El mínimo de 1.000 unidades es sobre el total del pedido (suma de las líneas) y es obligatorio, sin
  excepciones** (decisión del dueño, 13/11/2026; antes era informativo). Un total menor responde `422` con
  `errores: ["minimo"]`, sin guardar nada ni mandar mail; 1.000 exactos se acepta. El código `minimo` no es un
  campo del formulario: el frontend puede mostrar "El pedido mínimo es de 1.000 unidades en total" y remitir al
  WhatsApp. El JS del formulario ya impide enviar por debajo del mínimo, así que el 422 llega solo con un POST
  directo o sin JavaScript (que vuelve a `?error=1`). Si hay errores en las líneas (`bolsas[i][...]`), se
  informan esos y no `minimo`. Cada rechazo se cuenta en `rechazos_robots.minimo` del export (v5).
- Las cantidades se muestran con separador de miles: `1000` → `1.000`.
- Los saltos de línea de `mensaje` se preservan; en el resto de los campos se reemplazan por espacio
  (evita inyección de cabeceras en el asunto del mail).

## 4. Formato de respuesta

### 4.1 Con `Accept: application/json` (camino normal, lo usa el JS)

| Caso | HTTP | Cuerpo |
|---|---|---|
| Enviado (mail a MadyPack OK) | 200 | `{"ok": true, "valor_estimado": 200000, "id_transaccion": 123}` (ver abajo) |
| Validación fallida | 422 | `{"ok": false}` |
| Límite por hora superado | 429 | `{"ok": false}` |
| Falló el envío del mail a MadyPack | 500 | `{"ok": false}` |
| Honeypot o envío demasiado rápido (robot) | 200 | `{"ok": true, "valor_estimado": null, "id_transaccion": null}` (silencioso) |

Campos del caso de éxito (SPEC 09):

- `valor_estimado`: monto estimado en ARS, sin IVA, como número entero. Se redondea a la centena. Es `null` si no hay precio para alguna bolsa. Hoy la fuente de precios es `SinPrecios`, así que siempre es `null` hasta que exista una lista de precios.
- `id_transaccion`: id de la cotización guardada, para que la medición no cuente dos veces. Es `null` en la respuesta silenciosa a un robot.
- Los errores (`422`, `429`, `500`) responden solo `{"ok": false}`, o `{"ok": false, "errores": [...]}` en la validación. No traen los campos de éxito.
- El camino sin JavaScript (§4.2) no cambia: sigue con el redireccionamiento `303`.

Qué hace el JS con cada caso (`index.html` ~l. 647–670):

- `r.json()` falla o no es JSON → se trata como `{ok: false}`.
- `ok: true` → pantalla "¡Gracias por contactarte!" con el mensaje de éxito. La medición (`medicion.js`) registra la conversión con `id_transaccion` y, si `valor_estimado` no es `null`, con `value` y `currency: "ARS"`. Solo si el visitante dio su consentimiento.
- `ok: false`, o error de red → mensaje "No pudimos enviar tu solicitud…" con enlace a WhatsApp.
- El JS **no lee** los errores por campo del servidor. Las validaciones de campo ya se muestran en el
  cliente. El backend puede devolver `"errores": ["email", ...]` como dato extra sin romper nada.
- Mientras espera, el botón queda deshabilitado con texto "Enviando…".

### 4.2 Sin JavaScript (camino de respaldo del PHP)

Si la petición no pide JSON, el PHP responde `303` a `index.html?enviado=1#cotizar` o
`index.html?error=1#cotizar`. El JS de la página muestra éxito si ve `enviado=1` (no muestra nada
especial para `error=1`). Ver P7.

### 4.3 Método distinto de POST

El PHP redirige con `303` a `index.html#cotizar`. En FastAPI: `405`.

### 4.4 `GET /api/resenas` (reseñas de Google)

Alimenta la sección de opiniones. Siempre responde `200` con este formato; sin
datos, `promedio: null`, `total: 0`, `url: ""` y `resenas: []`, y el front se queda con el enlace a Google.

```json
{"promedio": 4.8, "total": 37, "url": "https://maps.google.com/?cid=...",
 "resenas": [{"autor": "María G.", "estrellas": 5, "texto": "…", "fecha": "hace 2 semanas"}]}
```

- Fuente: Places API (New) desde el servidor, detrás del puerto `FuenteResenas`
  (`adapters/resenas/google_places.py`). Pide solo `rating,userRatingCount,googleMapsUri,reviews`.
- Hasta 3 reseñas, texto plano (espacios normalizados, `texto` hasta 600 caracteres), sin foto ni otros datos.
- Caché en memoria de 6 h; ante un error se conserva la última respuesta buena (reintento a los 5 min).
- `GOOGLE_PLACES_API_KEY` (secreta, en la cabecera `X-Goog-Api-Key`, nunca en la URL ni en logs) y
  `GOOGLE_PLACE_ID` van juntas; sin ellas, lista vacía. Timeout `GOOGLE_PLACES_TIMEOUT_SEG` (3 s).
- Costo: pedir `reviews` activa el SKU Place Details Enterprise + Atmosphere. Con la caché son como mucho 4
  llamadas por día. Estimación sin cifra verificada: el dueño confirma el SKU y fija un tope de cuota en Google Cloud.
- La sección `#opiniones` sigue `hidden` hasta que la clave esté cargada y se pruebe en staging.

### 4.5 Verificación anti-robots (Cloudflare Turnstile)

Opcional y apagada por defecto. Solo rige si el servidor tiene `TURNSTILE_SECRET`; sin él, el campo
`cf-turnstile-response` se ignora y **todo funciona como antes** (no se exige token y el tope por hora no baja).
Con `TURNSTILE_SECRET`:

- El widget agrega al formulario el campo `cf-turnstile-response`. Después del honeypot, el tiempo mínimo y la
  validación, el backend lo verifica contra `https://challenges.cloudflare.com/turnstile/v0/siteverify`
  (timeout `TURNSTILE_TIMEOUT_SEG`, 3 s; se envía la IP del cliente).
- Token presente y rechazado: `422` con `errores: ["verificacion"]`, sin guardar ni mandar mail.
- Cloudflare no responde (timeout, red, 5xx, respuesta ilegible o error de configuración): **se deja pasar** el
  envío y se cuenta como `verificacion_no_disponible`, aparte de los rechazos.
- Sin token (sin JavaScript): se acepta, pero con un tope más bajo, `LIMITE_ENVIOS_HORA_SIN_VERIFICACION`
  (2 por hora por IP) que cuenta **solo los envíos sin token**, en un contador aparte: un envío con token no lo
  consume. El límite normal (`LIMITE_ENVIOS_HORA`, 5) sigue contando todos los intentos de la IP, con y sin token.
  Siguen rigiendo el honeypot, el tiempo mínimo y el mínimo de 1.000.
- Un token sirve una sola vez: el frontend reinicia el widget después de cada intento.
- La clave secreta no se escribe en ningún log ni respuesta. Orden de activación: `docs/guias/activacion-turnstile.md`.

### 4.6 `POST /api/consultas` («Escribinos», SPEC 20)
> **Retirado (#124, commit 9c687a0).** La ruta se borró al eliminar el formulario «Escribinos». Ya no responde en ningún modo. Esta sección queda como registro histórico.
- Mismos campos de contacto que el formulario (`nombre`, `empresa`, `email`, `celular`, `novedades`), más `mensaje`, que es
  **obligatorio** (hasta 2000 caracteres; lo que sobra se recorta). Los campos `bolsas[i][…]` se ignoran.
- Mismas protecciones y respuestas que `/api/cotizaciones`: `Sec-Fetch-Site`, honeypot `web`, tiempo `t`, Turnstile, límite
  por IP (compartido con el formulario) e `Idempotency-Key`. Errores 422 con `["email", "mensaje", "nombre", …]`.
- Un cuerpo vacío (`{}`) **no** da 422 con `Accept: application/json`: sin `t` (tiempo de relleno) se trata como envío demasiado rápido, el mismo rechazo silencioso de `/api/cotizaciones` (`200 {"ok": true, "valor_estimado": null, "id_transaccion": null}`; cuenta 1 intento y 1 rechazo, no crea cotización y no revela la causa). Sin ese `Accept` vuelve a `/index.html?error=1#escribinos`. El 422 con la lista de campos aparece cuando `t` es válido y faltan datos.
- Sin JavaScript vuelve a `/index.html?enviado=1#escribinos` (o `?error=1#escribinos`).
- Se guarda en `cotizaciones` con `canal_entrada = 'correo'`, sin bolsas ni valor estimado.
- Ventas recibe «Consulta web (Escribinos) · <nombre>», con `Reply-To` al cliente. **Todavía no se envía confirmación al
  cliente** (`estado_confirmacion = 'no_aplica'`): su texto es público y espera la aprobación del dueño (issue #448).

### 4.7 `GET /api/whatsapp` (SPEC 20)
- Redirige (302) al enlace de WhatsApp con el mensaje predefinido. Cada **GET** suma un clic en `clics_whatsapp`
  (día de negocio y canal de atribución calculado con `canal_de` a partir de `utm_source`, `utm_medium` y `gclid`, todos
  opcionales). HEAD no cuenta. No se guarda IP, hash ni contenido. Si el conteo falla, la redirección sigue.

### 4.8 Asistente «Cotizá online» (SPEC 20)
Solo existe con `ES_WHATSAPP=false` (por defecto `ES_WHATSAPP=true` y las rutas dan 404). Solo JSON.
- `POST /api/asistente/conversaciones` con `{"token": "<cf-turnstile-response>"}`. Límite de
  `LIMITE_CONVERSACIONES_HORA` por IP, en una clave aparte de la del formulario: 429 al superarlo. Con Turnstile
  configurado, un token inválido da 422 y si Cloudflare no responde se deja pasar.
  Responde `{"ok": true, "id", "estado", "respuesta"}`.
- `POST /api/asistente/conversaciones/{id}/mensajes` con `{"texto": "..."}` (de 1 a 500 caracteres; si no, 422).
  Un id desconocido o ya purgado da 404. Después de 30 mensajes la respuesta es `limite_mensajes` y la conversación
  no avanza.
- `POST /api/asistente/conversaciones/{id}/audio` (solo si `ASISTENTE_AUDIO_MODELO_RUTA` está configurado, si no 404): recibe un clip
  WAV PCM 16-bit (hasta 1 MiB) en memoria. Si la confianza supera el umbral configurado avanza directo; si queda por
  debajo devuelve `confirmar_audio` para confirmar. Al derivar, el clip se reenvía a Chatwoot para escucha del asesor.
- `respuesta` es `{"clave", "opciones", "dato"}`: una clave fija (`preguntar_medida`, `confirmar`, `precio`,
  `derivar_<motivo>`…), las opciones del catálogo para los botones y un dato (resumen del pedido o precio sin IVA).
  Nunca repite el texto del cliente. Los textos que ve el cliente salen de las claves y los aprueba el dueño.
- Guarda la conversación sin texto libre y los mensajes no entendidos enmascarados. Entran en la purga diaria
  (12 meses).
- Reglas comerciales del asistente:
  - **Orden contacto → valor estimado:** tras confirmar el pedido, primero solicita datos de contacto (`confirmacion → contacto`) y luego informa el valor estimado (`contacto → precio → cierre`).
  - **Mínimo de 1.000 unidades:** aplica también a bolsas impresas con logo (confirmado por el dueño). Los pedidos menores a 1.000 unidades se tercerizan a un proveedor autorizado.
  - **Demora de entrega:** se informa al cliente un plazo estimado de 30 días (confirmado por el dueño).
  - **Modo conservador en producción (#314):** la composición pública (`router_asistente`) opera únicamente con reglas deterministas (`Lexico` + `IndiceFaq`), manteniendo apagados `clasificador_ngrams`, `motor_vectorial` y PageRank/HITS para priorizar la derivación a un asesor ante mensajes ambiguos.

## 5. Antispam

1. **Honeypot `web`**: el campo está oculto (`aria-hidden`, `tabindex=-1`, fuera de la vista). Si viene
   con algún valor → `200 {"ok": true}` y no se envía nada.
2. **Tiempo mínimo**: `t` < 3000 ms → mismo tratamiento silencioso. Si `t` no viene o es 0 (sin JS),
   el control no aplica.
3. **Límite por hora**: máximo **5 envíos por hora** desde la misma conexión (`MAX_ENVIOS_HORA = 5`).
   Ventana deslizante de 3600 s. Lo cuenta el PHP **antes** de enviar, así que un envío que falla también
   consume cupo. Exceso → `429`.
   - Clave: `sha256(IP + "|madypack")`. No se guarda la IP en claro, pero la sal es fija y la IPv4 tiene
     pocas combinaciones: es un seudónimo débil. En el backend conviene HMAC con secreto en variable de entorno.
   - Almacenamiento actual: `datos/limite.json` (archivo con lock). En el backend: tabla o Redis con TTL.
   - Detrás de un proxy hay que leer la IP real (`X-Forwarded-For` de confianza, solo desde el proxy).

Pendiente de decidir (P9): agregar un captcha invisible (Turnstile o hCaptcha) como capa extra. El
frontend no lo tiene hoy; sumarlo requiere cambios en el HTML.

## 6. Mails

Ambos se envían en `multipart/alternative` (texto plano + HTML), `Content-Type: text/…; charset=UTF-8`,
con base64. El remitente es una casilla del mismo dominio (`web@madypack.com.ar`, nombre visible "MadyPack").

### 6.1 A MadyPack (siempre que el formulario sea válido y no sea robot)

- **Para:** `contacto@madypack.com.ar`
- **Responder a:** email del cliente
- **Asunto:** `Cotización web · {Nombre y apellido} · {Total} u. · {N} tipos de bolsa`.
- **Cuerpo:** título "Nueva solicitud de cotización", fecha y hora (zona `America/Argentina/Buenos_Aires`),
  una tabla del pedido con una fila por tipo de bolsa y el total, y una tabla con los datos de contacto,
  Comentarios y Acepta promociones. Los campos vacíos se muestran como "—".
- El email del cliente es un enlace `mailto:`.

### 6.2 Confirmación al cliente (si `MAIL_CONFIRMACION = true` y el mail a MadyPack salió bien)

- **Para:** email del cliente
- **Responder a:** `contacto@madypack.com.ar`
- **Asunto:** `Recibimos tu solicitud de cotización · MadyPack`
- **Cuerpo:** saludo con el primer nombre, aviso de que un asesor se va a comunicar por e-mail, resumen
  con *Tu pedido* (una fila por tipo de bolsa y el total) y *Tus datos de contacto* (nombre, empresa,
  email, celular, acepta promociones), botón a WhatsApp, pie con dirección y aviso de derecho de acceso,
  corrección, eliminación y baja.
- **No incluye Comentarios** a propósito: evita que el formulario se use para mandar texto libre a terceros.

### 6.3 Errores de envío

- Si falla el mail a MadyPack → no se manda la confirmación y la respuesta es `500`, **pero la fila
  igual se guarda en el CSV** (ver §7). Un reintento del cliente genera un duplicado.
- Si falla la confirmación → no afecta la respuesta (`200`), solo queda `No` en la columna
  "Confirmación al cliente" del CSV.

En el backend, el envío debe ser un puerto de aplicación (`Correo`) con una implementación por SMTP
o por API de proveedor. Hoy se usa la función `mail()` de PHP (pregunta P5).

## 7. Almacenamiento

### 7.1 Hoy

Archivo `datos/cotizaciones.csv`:

- Separador `;`, UTF-8 con BOM (para que Excel lea los acentos).
- Columnas, en orden: `Fecha` (`d/m/Y H:i`, hora local de Buenos Aires, sin segundos ni zona), los 11 campos
  de §3 (con sus nombres en español), `Mail a MadyPack` (`Sí`/`No`) y `Confirmación al cliente` (`Sí`/`No`).
- Protección contra fórmulas: una celda que empieza con `=`, `+`, `-` o `@` se prefija con `'`.
- Se escribe con `flock`. Se abre con Excel o Google Sheets para mandar promociones.
- Protección de acceso: solo la regla `RewriteRule ^datos/ - [F,L]` de `.htaccess`. Depende de que
  mod_rewrite esté activo.

### 7.2 Propuesta para el backend

Tabla `cotizaciones` (SQLite al principio, PostgreSQL si crece), **fuera de cualquier carpeta pública**:

| Columna | Tipo | Nota |
|---|---|---|
| `id` | entero / UUID | clave primaria |
| `creada_en` | timestamp con zona (UTC) | la fecha local se calcula al mostrar |
| `nombre`, `empresa`, `email`, `celular` | texto | `email` normalizado a minúsculas |
| `bolsas` | texto (JSON) | detalle del pedido, una entrada por tipo de bolsa |
| `cantidad` | entero | total del pedido; el formato "unidades" se hace al mostrar |
| `tamano`, `manija`, `papel`, `logo` | texto | solo con datos en filas anteriores a `bolsas`; en las nuevas quedan vacías |
| `comentarios` | texto, máx. 1000 | |
| `acepta_promociones` | booleano | ver §8 |
| `consentimiento_at` | timestamp | fecha del consentimiento; igual a `creada_en` mientras el formulario lo capture |
| `consentimiento_version` | texto | versión del texto de privacidad mostrado en el momento |
| `mail_madypack_enviado`, `confirmacion_enviada` | booleano | |
| `ip_hash` | texto | HMAC, solo para antispam; ver retención (P10) |

Reglas:

- Guardar la fila **antes** de enviar los mails, con estado `pendiente` → `enviada` / `fallida`. Así un
  reintento no duplica y queda rastro de lo que falló (corrige el problema de §6.3).
- Exportación para la herramienta de mailing: endpoint o script que genere el CSV con el mismo formato
  de hoy (BOM, `;`, protección de fórmulas), solo para el equipo.
- Bajas (derecho de baja / supresión): hoy se hacen a mano en la planilla. Propuesta: campo
  `acepta_promociones = false` y `baja_at` con una ruta de baja (decidir, P11).

## 8. Consentimiento de promociones (Ley 25.326)

Estado actual:

- El checkbox `novedades` viene **marcado por defecto** (`checked` en el HTML). El comentario del HTML dice
  "premarcado a pedido de MadyPack; se puede desmarcar".
- El texto dice: "Quiero recibir novedades y promociones de MadyPack por e-mail. Puedo desmarcar la casilla o
  darme de baja cuando quiera." Hay un párrafo con el uso de los datos y link a la política de privacidad.
- Lo que se guarda: `Sí`/`No` y la fecha del envío (`Fecha`), por persona.
- El mail de confirmación repite si aceptó o no, y cómo darse de baja.

Riesgos a revisar con un abogado (no es una conclusión legal):

- Una casilla **premarcada** puede no cumplir el requisito de consentimiento libre, expreso e informado.
  La alternativa habitual es dejarla desmarcada por defecto (P11). Las dos cosas son decisiones del dueño.
- Falta registrar **qué texto** se mostró (versión de la política) y el medio de baja con su fecha.
- La política de privacidad tiene placeholders sin completar: `[Razón social de la cooperativa]` y `[XX-XXXXXXXX-X]`
  (CUIT). Hay que completarlos antes de publicar (ver la nota "Antes de publicar" en `frontend/LEEME.md`).

## 9. Arquitectura propuesta del backend

Capas de siempre (como `www-madypack` antes), sin Jinja2:

```
backend/
  pyproject.toml            FastAPI, pydantic v2, pydantic-settings, SQLAlchemy (o sqlite3), pytest
  .env.example              variables de configuración (sin valores reales)
  src/cotizaciones/
    domain/                 entidades y reglas puras, sin framework
      cotizacion.py         Cotizacion; Cantidad (>= 1000); enums Manija, Papel, Logo, Tamano (10 medidas)
      errores.py            ValidacionError, LimiteExcedido
    application/           casos de uso y puertos (interfaces)
      registrar_cotizacion.py   valida, aplica antispam, guarda, envía mails, devuelve resultado
      puertos.py            RepositorioCotizaciones, Correo, LimiteEnvios, Reloj, GeneradorDeIds
    adapters/
      api/                  router FastAPI /api/cotizaciones, parseo de formulario, mapeo de errores a 422/429/500
      persistencia/         repositorio (SQLite/PostgreSQL)
      correo/               implementación SMTP o API del proveedor
      plantillas/           mails como funciones Python que devuelven texto y HTML (sin Jinja2)
    infrastructure/
      config.py             lectura de variables de entorno
      wiring.py             composición: arma las dependencias
      limite.py             contador por hora (tabla o Redis)
      logging.py
  tests/
    domain/                 reglas puras
    application/            casos de uso con dobles de prueba (fakes) de los puertos
    adapters/               contrato del repositorio y de correo; plantillas
    api/                    TestClient: cada código de respuesta de §4
```

Reglas del caso de uso (mismo orden que el PHP, para no cambiar comportamiento):

1. Honeypot / tiempo mínimo → 200 silencioso, sin guardar ni enviar.
2. Límite por hora → 429.
3. Limpieza y validación → 422 con la lista de campos (dato extra, §4.1).
4. Guardar la cotización (estado `pendiente`).
5. Mail a MadyPack → si falla, estado `fallida` y 500.
6. Confirmación al cliente si está activada y el paso 5 salió bien.
7. Actualizar estados y responder 200.

Qué sirve el frontend (dos opciones; decidir, P12):

- **A. Apache + proxy (recomendada si el VPS tiene Apache con `mod_proxy`):** Apache sirve `frontend/`
  (con `.htaccess`: HTTPS, cabeceras, caché) y reenvía `/api/*` a `uvicorn` en `127.0.0.1`. El
  frontend no cambia más que el `action`. La base queda fuera de la raíz web.
- **B. FastAPI sirve todo:** `StaticFiles` para `frontend/` y la API en `/api`. Un solo proceso, pero hay
  que trasladar a la app las cabeceras y redirecciones del `.htaccess`.

Despliegue (cuando corresponda, con aprobación del dueño): `uvicorn` como servicio systemd, variables de
entorno en un archivo fuera del repo, base y logs fuera de la raíz pública.

## 10. Dependencias externas (preguntas para el dueño)

Lo que el frontend asume y no está en el repo. No se inventan respuestas.

| Dato | Dónde está hoy | Pregunta |
|---|---|---|
| Precios | No aparecen en el HTML. El título dice "a precio de fábrica". | **P1.** ¿Se van a mostrar precios? ¿De dónde salen (planilla, ERP, a mano)? |
| Catálogo de productos (3 tarjetas) | HTML fijo; `data-papel` y `data-manija` precargan el formulario. | **P3.** ¿Cambia seguido? ¿Quién lo edita y dónde está la fuente de verdad? |
| Medidas (`tamano`) | Duplicadas en el HTML y en el PHP. | **P3b.** ¿La lista se mantiene en un solo lugar (por ejemplo, un endpoint `/api/opciones`)? |
| Pedido mínimo 1.000 unidades | Duplicado en el HTML (`min`), el JS, el PHP y el texto. | **P2 — resuelta por el dueño el 13/11/2026:** es fijo y obligatorio; el backend lo exige (422 `minimo`). |
| Reseñas de Google | No están. `LEEME.md` describe una opción con Google Places. | **P4.** ¿Se quieren? Requiere cuenta de Google Cloud con facturación y una clave de API. |
| Mapa de Google (iframe) | Embebido en `index.html`. Google recibe datos del visitante. | **P4b.** ¿Se mantiene? Queda reflejado en la política de privacidad. |
| WhatsApp, dirección, teléfono, mail | Hardcodeados en varios lugares del HTML y del PHP. | **P13.** ¿Se centralizan en configuración? |
| URL canónica y `og:url` | Apuntan a `https://madypack.com.ar/` (`index.html` l. 10 y 20; `politica-de-privacidad.html` l. 8). | **P14 resuelta** (decisión del dueño, 22/10/2026): la URL de producción es `https://madypack.com.ar/`. |
| Razón social y CUIT | Placeholders en la política de privacidad. | **P15.** ¿Cuáles son los datos legales de la cooperativa? |
| Casilla de mail | `web@madypack.com.ar` y `contacto@madypack.com.ar`. | **P5.** ¿Hay SMTP o API de correo disponible en el VPS? ¿Se usa `mail()` o SMTP? |

## 11. Preguntas abiertas (resumen)

- **P1.** ¿Se van a mostrar precios? ¿Fuente de datos?
- **P2 (resuelta, 13/11/2026).** `cantidad` es obligatoria y el mínimo de 1.000 sobre el total es fijo, sin excepciones.
- **P3.** Catálogo y medidas: ¿fuente de verdad y frecuencia de cambios?
- **P4.** ¿Reseñas de Google y mapa: se mantienen?
- **P5.** Correo: ¿`mail()` del hosting o SMTP / API? ¿Qué casilla?
- **P6.** ¿Se mantiene el registro de cada envío en un CSV como base de clientes, o solo la base de datos?
- **P7.** ¿Se mantiene el camino sin JavaScript (redirección `303`)?
- **P8.** Valores fuera de lista en `manija`, `papel`, `logo`, `tamano`: ¿se descartan en silencio o se rechaza con 422?
- **P9.** ¿Agregar captcha invisible (Turnstile / hCaptcha)?
- **P10.** Retención: ¿cuánto tiempo se guarda la fila y el hash de IP?
- **P11.** Consentimiento: ¿casilla premarcada o desmarcada por defecto? ¿Revisión legal antes de publicar?
- **P12.** Arquitectura de serving: ¿Apache con proxy (A) o FastAPI sirve todo (B)? ¿Qué tiene el VPS?
- **P13.** ¿Datos de contacto en un archivo de configuración?
- **P14. Resuelta** (decisión del dueño, 22/10/2026): la URL de producción es `https://madypack.com.ar/` (ver `docs/decisiones-pendientes.md` del repo padre).
- **P15.** Datos legales de la cooperativa para la política de privacidad.

## 12. Pendientes que no bloquean el backend

- Los mails tienen texto fijo en el PHP. Revisar redacción con el dueño antes de migrar.
- La protección del `datos/` depende de `.htaccess`. El backend no debe guardar nada en una carpeta pública.
- El formulario no tiene un identificador de versión; si cambian campos, hay que coordinar frontend y backend.
