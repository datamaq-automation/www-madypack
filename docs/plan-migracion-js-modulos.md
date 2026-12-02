# Plan: migración del JavaScript de index.html a módulos ES (Issue #76)

Estado: **plan, sin ejecutar**. Sin build ni frameworks. Cada PR ≤ 400 líneas cambiadas, con sus pruebas (Node, como
`backend/tests/frontend/`). Todo cambio en `frontend/` que no sea de contenido necesita autorización del dueño en el
Issue; el bloque `MP_MEDICION` no se toca.

## Punto de partida (develop)
`index.html` tiene 946 líneas. Quedan dos `<script>` en línea: líneas 74-81 (pequeño) y 607-944 (el formulario y la
interfaz, unas 340 líneas). Ya son módulos: `medicion/` (medicion, consentimiento, valor) y `cotizacion/dominio.js` y
`cotizacion/envio.js`. El 30/11/2026 se borró `envio.js` porque nada lo usaba (el envío real es el bloque en línea); el PR 4 lo crea de nuevo.

## Orden de PRs
1. **Inventario y pruebas de caracterización.** Documentar qué hace cada bloque del script en línea (líneas, funciones,
   dependencias del DOM) y agregar pruebas que fijen el comportamiento actual de lo que ya es puro (total, mínimo, celular).
   Sin cambiar `index.html`. ~150 líneas.
2. **`cotizacion/lineas.js`** (adaptador del DOM de las líneas del pedido: agregar, quitar, leer cantidades), con el DOM
   por parámetro. Pruebas con un DOM simulado mínimo. ~250 líneas con el recorte en `index.html`.
3. **`cotizacion/formulario.js`** (validación, mensajes de error, total y aviso del mínimo), usando `dominio.js`. ~300 líneas.
4. **Envío por `envio.js`**: `formulario.js` llama a `enviarPedido` con el cliente `fetch` y `mpTrack` como medición.
   Se recrea `envio.js` con la forma de hoy (pasa `id_transaccion` y `valor_estimado`). Prueba de que el evento
   lleva `transaction_id` y, con precio, `value` y `currency`. ~200 líneas.
5. **Resto de la interfaz** (menú, desplazamientos, banner de cookies si queda fuera de `medicion/`), un módulo por
   funcionalidad en `assets/js/ui/`. Uno o dos PRs de ≤ 300 líneas.
6. **Limpieza:** quitar el `<script>` en línea, ajustar el import map y `?v=__VERSION__` (hay prueba que impide `?v=`
   fijo), y agregar una prueba que falle si queda JavaScript en línea.

## Reglas para cada PR
- `index.html` sigue funcionando en cada paso (verificación manual en staging y `scripts/smoke-consentimiento.mjs`).
- La medición nunca bloquea el envío (`try/catch` en `mpTrack`, ya probado).
- Los `.js` conservan `?v=__VERSION__` y la caché con revalidación (VirtualHost).
- Riesgo principal: el orden de carga (los módulos son diferidos); el PR 2 define cómo se espera al DOM.
- Rollback: cada PR se revierte solo, porque el script en línea sigue como respaldo hasta el PR 6.

## Pendientes ajenos al código (del Issue)
Cloudflare *Browser Cache TTL* y las plantillas de VirtualHost en producción (cambios de panel y de servidor, OK del dueño).

## Diseño del PR 3: `cotizacion/formulario.js` (preparación, sin código)

Estado: diseño por escrito. **No se implementa hasta que el dueño autorice el PR 3 en el Issue #76**
(regla de arriba: cambio de `frontend/` que no es contenido). Lo que sigue está verificado contra el bloque
en línea de `index.html` (líneas 718 a 1060, `develop` 5c9dfd3).

### Qué sale del bloque en línea y a dónde va
| Parte del bloque en línea | Destino | Notas |
|---|---|---|
| Validación: `MESSAGES`, `kind`, `fieldError`, `showError`, `watch`, la delegación de cantidades | `cotizacion/formulario.js` | `fieldError` ya es casi pura: recibe el input y devuelve texto. Ver más abajo. |
| Total y aviso de mínimo: `updateTotal`, `fmt` | `cotizacion/formulario.js` | La regla (`MIN_TOTAL`) sigue en `cotizacion/dominio.js`; acá solo el texto. |
| Éxito y fallo: `showSuccess`, `showFailure`; «Nueva cotización» | `cotizacion/formulario.js` | `showFailure` lee el enlace de WhatsApp del DOM. |
| Origen de la visita (UTM, `gclid`, referrer, `pagina_entrada`) | `cotizacion/origen.js` | Según el inventario (PR 3). Es pura salvo por `location` y `document.referrer`: se pasan por parámetro. |
| Envío (`submit`, `fetch`, `mpTrack('pedido')`) | **No entra en PR 3** | Es el PR 4 (`cotizacion/envio.js`). En PR 3 el `submit` sigue en línea y solo llama a funciones del módulo. |
| Verificación anti-robots (Turnstile) | **No entra en PR 3** | No está asignada en el plan. Se queda en línea hasta un PR propio. |
| Tema, menú, reseñas, URL | Fuera de este PR | PR 5. |

### Funciones que cruzan la frontera (parámetros, no globales)
`crearFormulario({ form, status, area, success, lineas, minimoTotal, enlaceWhatsapp, medir, depurar })`:
- `form`, `status`, `area`, `success`: elementos del DOM. Nada se busca con `document.getElementById` dentro del módulo.
- `lineas`: el adaptador de `cotizacion/lineas.js` ya creado en `index.html`; el módulo no lo crea.
- `minimoTotal`: viene de `dominio.js` (`MINIMO_TOTAL`), no se repite el número.
- `enlaceWhatsapp`: el `href` del enlace `.js-whatsapp`, leído en línea y pasado como texto.
- `medir` y `depurar`: **funciones** que llaman a `mpTrack` y `mpDebug`. El módulo nunca las captura al cargar.

### Globales que usa hoy el bloque y qué pasa con cada uno
- `window.mpTrack` y `window.mpDebug`: el bloque los llama como globales **en el momento del evento**. El módulo recibe `medir` y `depurar`
  por parámetro, y en línea se pasan así: `medir: (n, d) => mpTrack(n, d)`. Así un `mpTrack` que llegue después no se pierde.
- `Date.now()`, `location`, `document.referrer`, `history.replaceState`, `URLSearchParams`: se usan dentro de `origen.js` y de `crearFormulario` solo en la
  función que las necesita. Los parámetros de la URL (`enviado`, `error`) siguen en línea hasta PR 5.
- `localStorage`: no lo usa el formulario (es del tema).

### Cómo se verifica que `mpTrack` se llama igual
1. **Caracterización antes de mover** (la misma técnica de `test_index_script_en_linea.py`): una prueba en Node que carga el
   bloque en línea y el módulo nuevo con un `window.mpTrack` que graba la llamada (nombre y payload). Para cada escenario
   (campo vacío, total bajo el mínimo, verificación sin marcar, éxito, fallo) los dos registros deben ser **idénticos**.
2. **Prueba de que no se captura**: el módulo no guarda `window.mpTrack` en una variable al cargar (texto + prueba): la llamada
   se hace con `medir(...)` en el momento del evento.
3. **Orden de carga**: `medicion.js` es un `<script type="module">` que está antes en el documento (línea 159) que el bloque
   en línea (718), así que `window.mpTrack` ya existe cuando corre el formulario. El respaldo condicional (#416) queda igual.
4. **En staging**: `scripts/smoke-consentimiento.mjs` y, con `?probar-medicion=1`, la consola debe mostrar los mismos eventos
   que antes del cambio (`generate_lead_error` en el fallo, `form_submit_attempt` en el clic).

### Riesgos y rollback
- Riesgo principal: cambiar el orden de los eventos o el payload de `form_submit_attempt`, `generate_lead_error` o `pedido`.
  Lo cubre la caracterización del punto 1.
- Riesgo secundario: un error en `formulario.js` deja el formulario sin validar. Por eso el `submit` sigue en línea en PR 3.
- Rollback: revertir el PR. El bloque en línea sigue como respaldo hasta PR 6.
