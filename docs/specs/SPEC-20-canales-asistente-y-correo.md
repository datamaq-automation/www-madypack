# SPEC 20: canales «Cotizá online» (asistente por reglas) y «Escribinos» (correo)

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](../margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: **SPEC técnica, en implementación por etapas.** Requisitos: `mady/docs/specs/20-canales-asistente-y-correo.md`
(decisiones del dueño del 05/12/2026). Este documento dice **cómo** se implementa en `www-madypack`; ante una
contradicción con los requisitos, valen los requisitos y se corrige este archivo.

## 1. Decisiones técnicas (de la sesión `www-madypack`)

| # | Decisión | Motivo |
|---|---|---|
| T1 | La columna nueva se llama **`canal_entrada`**, no `canal`. | `canal` ya existe como regla de atribución (`domain/cotizaciones/canales.py`: `google_ads`, `meta`, `ia`…). Son dos ejes distintos: por dónde entró la consulta y de qué campaña vino. |
| T2 | Valores de `canal_entrada`: `formulario`, `correo`, `asistente`. Default `formulario`, así las filas viejas quedan bien clasificadas sin migrar datos. | El formulario actual es el único canal que existía. |
| T3 | Los clics a WhatsApp **no** van a la tabla `cotizaciones`. Se cuentan en una tabla agregada `clics_whatsapp` (día, canal de atribución, cantidad), sin IP ni datos personales. | Un clic no es una consulta. M1 y M2 necesitan el conteo, no a la persona. |
| T4 | «Escribinos» usa un endpoint hermano **`POST /api/consultas`**, que reusa el mismo pipeline de protecciones que `POST /api/cotizaciones`: sec-fetch-site, Turnstile, honeypot, tiempo mínimo, límite por IP, idempotencia, verificación de correo (SPEC 16) y bandeja de salida. Se guarda en `cotizaciones` con `canal_entrada = 'correo'` y los campos de producto vacíos. | Una sola tabla para medir y para la retención (SPEC 14). No hace falta otro esquema de purga. |
| T5 | El dominio del asistente es un contexto nuevo: `backend/src/domain/asistente/`, puro (sin FastAPI, SQLite ni otros contextos). Los casos de uso y puertos van en `backend/src/asistente/application/` y los adaptadores en `backend/src/asistente/adapters/`. | Regla de dominio del 02/12/2026 (`mady/CLAUDE.md`). |
| T6 | El precio entra por un puerto `CotizadorDePedido` (Protocol) en `asistente/application`. La implementación vive en `infrastructure/app.py` y llama a la `FuentePrecios` existente. El asistente no importa `precios` ni `presupuestos`. | Un contexto no importa a otro. |
| T7 | Sin dependencias nuevas para las etapas 1 a 4: normalización, stemming, distancia de edición, gramática y TF-IDF se hacen con la biblioteca estándar. scikit-learn entra recién en la etapa 6 (BSD-3-Clause, compatible con AGPL) y pasa antes por la auditoría de dependencias. | Superficie mínima. El volumen (cientos de preguntas frecuentes, frases cortas) no justifica más. |
| T8 | Léxico, preguntas frecuentes y umbrales van en YAML versionado bajo `backend/src/asistente/contenido/` (no `datos/`: `.gitignore` ignora toda carpeta `datos/`, donde vive la base). El léxico de producto **se genera desde el catálogo** (`catalogo/`) al arrancar; el YAML solo agrega sinónimos y variantes. | Una sola fuente de verdad para medidas, papeles y manijas. |
| T9 | Determinismo: misma entrada y mismo estado, misma salida. Sin azar ni hora en el dominio (el reloj entra por puerto). | Explicable y testeable con un corpus de regresión. |

## 2. Etapa 1: `canal_entrada`, «Escribinos» y orden de botones

### 2.1 Base de datos
- `esquema.py`: `canal_entrada TEXT NOT NULL DEFAULT 'formulario'`. Es una columna nueva y se anota en los riesgos del
  PR `develop` → `main` con respaldo previo (regla de AGENTS.md).
- Tabla `clics_whatsapp(dia TEXT, canal TEXT, cantidad INTEGER, PRIMARY KEY(dia, canal))`, con upsert.
- El export (`exportar_cotizaciones.py`) agrega la columna `canal_entrada`.

### 2.2 `POST /api/consultas`
> **Retirado (#124, commit 9c687a0).** La ruta se borró al eliminar el formulario «Escribinos». Ya no responde en ningún modo. Esta sección queda como registro histórico.
- Campos: `nombre` (obligatorio), `empresa` (opcional), `email` (obligatorio), `telefono` (opcional), `mensaje`
  (obligatorio, máximo 2000 caracteres) y `consentimiento` (obligatorio), más los ocultos de atribución, honeypot y
  Turnstile, como en el formulario actual.
- Respuestas iguales al formulario: JSON si el cliente lo pide; si no, redirección 303 a `/?enviado=1#escribinos`.
- El correo a ventas usa la misma casilla y la misma plantilla base, con el asunto «Consulta (Escribinos)» y el mensaje
  escapado. Confirmación al cliente y verificación como en SPEC 16.

### 2.3 `GET /api/whatsapp`
- Hoy el sitio enlaza directo a `api.whatsapp.com`. El botón pasa a enlazar a
  `/api/whatsapp?utm_source=…&utm_medium=…&gclid=…`, con los valores que `index.html` ya captura. El backend calcula el
  canal con `canal_de` (la clasificación no se duplica en JS), suma un clic en `clics_whatsapp` y redirige igual que
  ahora. Solo cuenta GET: HEAD (vistas previas, verificadores) no suma. Si el conteo falla, la redirección sigue.
- Hay tres enlaces `js-whatsapp` (contacto, fila de contacto y botón flotante `mp-wa-float`): cambian los tres en el PR 4.

### 2.4 Frontend (lleva el OK del dueño en el issue antes del merge)
- El botón flotante de WhatsApp (`mp-wa-float`) es el de mayor visibilidad hoy. Se propone quitarlo o reducirlo; lo
  decide el dueño junto con los textos.
- Orden: «Cotizá online» (primario; mientras no exista el asistente, lleva al formulario actual), «Escribinos»
  (secundario, abre el formulario corto) y WhatsApp (terciario: enlace de texto o botón fantasma, de menor jerarquía).
- Textos propuestos en el issue. No se publica nada sin la aprobación del dueño.

## 3. Etapa 2: comprensión del texto (dominio `asistente`)

| Módulo | Contenido | Tests |
|---|---|---|
| `normalizacion.py` | Minúsculas, sin tildes, espacios; números en letras («quinientas» → 500, «mil», «dos mil quinientas»); medidas («30x40», «30 x 40 cm», «30 por 40») → `Medida(ancho, alto[, fuelle])`. | Tabla de casos. |
| `morfologia.py` | Stemmer liviano para español (plurales, diminutivos -ita/-ito, género), con reglas propias. | «bolsas», «bolsita» y «bolsa» → mismo término. |
| `services.py` (léxico; términos en `value_objects.py`) | Léxico del catálogo más los sinónimos del YAML. Corrección de tipeo con Damerau-Levenshtein ≤ 1 (≤ 2 para palabras de más de 7 letras), solo contra el léxico. | «craft» → kraft; «retorsida» → retorcida. |
| `services.py` (gramática; `Slots` en `value_objects.py`) | Gramática chica independiente del contexto, con un parser recursivo descendente sobre tokens etiquetados: `PEDIDO → CANT? PRODUCTO ATRIB*`, `ATRIB → PAPEL | MEDIDA | MANIJA | IMPRESION | COLORES`. Produce los *slots*. | Corpus. |
| `services.py` (intención) | Modelo booleano de palabras clave: cotizar, pedido mínimo, plazos, envíos, materiales, persona, otro. Puerto `ClasificadorDeIntencion`; esta es la implementación `PorReglas`. | Corpus. |

Corpus de regresión: `backend/tests/asistente/corpus/*.yaml`, con frases sintéticas y su resultado esperado (*slots*,
intención, o «derivar»). Solo hay datos sintéticos: sirve también para la práctica profesionalizante.

## 4. Etapa 3: diálogo, precio y API
- `services.py` (diálogo; `Conversacion` y `Paso` en `entities.py`, `Respuesta` en `value_objects.py`): máquina de estados explícita `SALUDO → PEDIDO → CONFIRMACION → PRECIO → CONTACTO → CIERRE`, más
  `DERIVADA`. Pide solo los *slots* que faltan. Después de 2 intentos fallidos en un estado, ofrece opciones en botones; si
  vuelve a fallar, deriva.
- El precio sale del puerto `CotizadorDePedido`, con los *slots* validados contra el catálogo. Por debajo del pedido
  mínimo, o si la combinación no tiene precio, deriva. Leyenda fija: «precio orientativo, sujeto a confirmación».
  Con o sin IVA es un pendiente del dueño, y hasta que decida se muestra como lo muestre el motor hoy.
- API: `POST /api/asistente/conversaciones` (exige Turnstile y devuelve un id opaco) y
  `POST /api/asistente/conversaciones/{id}/mensajes` (texto de hasta 500 caracteres; devuelve la respuesta y las opciones).
  Límites: conversaciones por IP y hora, y un máximo de 30 mensajes por conversación.
- Persistencia: tabla `conversaciones` (id, estado, *slots*, precio dado, derivada, creada) y `mensajes_no_entendidos`
  (texto **enmascarado**: correos y teléfonos reemplazados antes de guardar, sin id de conversación ni IP). El contacto
  final crea una fila en `cotizaciones` con `canal_entrada = 'asistente'`. Todo entra en la retención de 12 meses
  (SPEC 14).
- Seguridad: el texto del cliente nunca se interpola en HTML sin escapar ni se ejecuta. Las respuestas salen solo de
  plantillas fijas, de las preguntas frecuentes aprobadas y del motor.

## 5. Etapa 4: preguntas frecuentes y widget
- `services.py` (FAQ; `PreguntaFrecuente` y `Coincidencia` en `value_objects.py`): TF-IDF con similitud coseno, propio (stdlib), sobre preguntas normalizadas y con stemming. Umbral en el
  YAML; por debajo del umbral, repregunta o deriva. El YAML arranca **vacío** en el repo: el contenido es texto público
  y lo aprueba el dueño.
- Widget: JS propio en `frontend/assets/js/asistente/`, sin scripts de terceros, compatible con la CSP vigente. Se prueba
  en staging. Lleva el OK del dueño.

## 6. Etapas 5 y 6
- 5: texto de privacidad y despliegue (los decide el dueño).
- 6: `ClasificadorDeIntencion` con Naive Bayes y k-medias sobre `mensajes_no_entendidos`, con scikit-learn. Entra solo si
  supera a las reglas en un conjunto de prueba separado (precisión, exhaustividad, matriz de confusión).

## 7. Plan de PR apilados a `develop` (cada uno < 400 líneas)

| PR | Etapa | Contenido | ¿Toca `frontend/`? |
|---|---|---|---|
| 1 | 1 | `canal_entrada` (esquema y registro) | No |
| 2 | 1 | `POST /api/consultas` («Escribinos») con las protecciones compartidas | No |
| 3 | 1 | Tabla `clics_whatsapp` y `GET /api/whatsapp` cuenta clics por canal | No |
| 3 bis | 1 | Export diario por `canal_entrada` y clics de WhatsApp (cambia el contrato que lee `mady-hub`: versión nueva del export) | No |
| 4 | 1 | Formulario «Escribinos», orden de botones y enlace a `/api/whatsapp` | **Sí: OK del dueño en el issue** |
| 5 | 2 | Normalización (números en letras, medidas) | No |
| 6 | 2 | Morfología y léxico desde el catálogo, con corrección de tipeo | No |
| 7 | 2 | Gramática, *slots*, intención por reglas y corpus | No |
| 8 | 3 | Máquina de estados (dominio) | No |
| 9 | 3 | Puerto de precio, caso de uso y persistencia con enmascarado | No |
| 10 | 3 | API del chat, límites y Turnstile | No |
| 11 | 4 | Preguntas frecuentes con TF-IDF (YAML vacío) | No |
| 12 | 4 | Widget | **Sí: OK del dueño** |

Las etapas que no tocan `frontend/` entran por la pre-autorización (menos de 400 líneas, `./scripts/ci.sh` en verde y
sin cambios de servidor). Las columnas nuevas se anotan en los riesgos del PR de release.

## 8. Pendientes del dueño (de la SPEC de requisitos)
Textos de los botones y del asistente; texto de privacidad; preguntas frecuentes; meta de participación de WhatsApp;
precio con o sin IVA en el asistente; licencia AGPL (versión, titular y fecha de publicación).
