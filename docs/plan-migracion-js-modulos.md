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
