# Inventario del JavaScript de `frontend/index.html` (Issue #76, PR 1 del plan)

Punto de partida de la migración a módulos ES (`docs/plan-migracion-js-modulos.md`). Solo describe lo que hay;
no cambia comportamiento. Las referencias de línea son de `develop` al 13/11/2026 y se corrigen en cada PR.

## Bloques en línea
| Bloque | Líneas | Qué hace | Destino previsto |
|---|---|---|---|
| Tema inicial | 74-81 | Lee `madypack-theme` de `localStorage` y fija `data-theme` antes de pintar (evita parpadeo). | Se queda en línea: tiene que correr antes del primer pintado. |
| Importmap y medición | 90-92 | Import map con `?v=__VERSION__`, `medicion-config.js` y `medicion/medicion.js` (módulo). | Ya migrado. |
| Script principal | 607-944 | Todo lo demás (tabla siguiente). | Módulos en `assets/js/ui/` y `assets/js/cotizacion/`. |

## Script principal, por funcionalidad
| Funcionalidad | Líneas | Dependencias del DOM | Módulo destino (PR del plan) |
|---|---|---|---|
| Interruptor de tema | 609-632 | `.mp-theme-toggle`, `data-theme`, `matchMedia` | `ui/tema.js` (PR 5) |
| Menú móvil | 634-650 | `.mp-menu-btn`, `#mp-nav`, Escape y clic fuera | `ui/menu.js` (PR 5) |
| Reseñas | 652-715 | `.mp-reviews` (oculta hasta tener reseñas reales, Issue #28) | `ui/resenas.js` (PR 5) |
| Origen de la visita | 725-744 | UTM y `gclid` de la URL, referrer, `pagina_entrada` → campos ocultos | `cotizacion/origen.js` (PR 3) |
| Líneas del pedido | 746-815 | `#mp-order-list`, `#mp-add-line`, `#mp-order-total`; usa `MAX_LINES=10` y `MIN_TOTAL=1000` | `cotizacion/lineas.js` (PR 2); las reglas ya están en `cotizacion/dominio.js` |
| Validación y mensajes | 817-852 | `input.validity`, `#<id>-error`, `aria-invalid` | `cotizacion/formulario.js` (PR 3) |
| Tarjetas de producto | 854-863 | `.mp-card` completa una línea vacía | `cotizacion/lineas.js` (PR 2) |
| Éxito y fallo | 865-875 | `#mp-success`, foco, enlace a WhatsApp | `cotizacion/formulario.js` (PR 3) |
| Envío | 877-925 | `fetch(form.action)`, `#mp-t` (tiempo antispam), `aria-busy`; llama a `mpTrack('pedido', …)` con `id_transaccion` y `valor_estimado` | `cotizacion/envio.js` (PR 4; el archivo se borró el 30/11 por no tener uso) |
| Nueva cotización | 927-937 | `#mp-new-quote`, reinicia `startTime` | `cotizacion/formulario.js` (PR 3) |
| Parámetros de la URL | 939-944 | Preselección por `?` | PR 5 |

## Duplicaciones que hay que mantener iguales mientras dure la migración
- `MAX_LINES = 10` y `MIN_TOTAL = 1000` (en línea) = `MAX_LINEAS` y `MINIMO_TOTAL` (`cotizacion/dominio.js`) =
  `MAX_BOLSAS` y `CANTIDAD_MINIMA` (`backend/src/domain/catalogo/value_objects.py`).
- Las opciones del selector (papel, manija, medida, logo) están en el HTML y en `domain/catalogo/value_objects.py`.
- El evento `pedido` lleva `id_transaccion` y `valor_estimado`: `medicion/valor.js` los convierte (SPEC 09).

Las pruebas de `backend/tests/frontend/test_index_script_en_linea.py` fijan estas igualdades y la forma del
evento, para que un PR de la migración que las rompa falle en el CI.
