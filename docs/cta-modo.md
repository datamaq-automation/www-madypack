# Modo del CTA del sitio (épica #474, #475)

Decisión del dueño (06/12/2026): una variable define cómo se presenta el contacto.

| Valor | CTA principal | WhatsApp |
|---|---|---|
| `original` (**por defecto**) | WhatsApp (decisión 23/11, #397) | Visible, por `/api/whatsapp` |
| `filtro` | «Escribinos» y/o asistente (#448) | Se entrega recién tras pasar el filtro (criterios: #480) |

## Dónde vive (opción A de #475)
- `MADY_CTA_MODO` en `instalar.env` (`original` o `filtro`; sin valor = `original`; otro valor aborta la instalación).
- `instalar.sh` reemplaza `__CTA_MODO__` en `frontend/assets/js/formulario-config.js`. Staging y producción pueden diferir.
- **Único punto de lectura en el frontend:** ese archivo normaliza (todo lo que no sea exactamente `filtro` da `original`) y publica `window.MP_CTA_MODO` y `<html data-cta-modo="…">` antes de pintar. El resto del JS y el CSS solo leen eso.
- La lectura del backend (envío del WhatsApp por correo) se agrega en #477, cuando haga falta.

## Cambiar de modo
Reinstalar el release con el valor nuevo. `formulario-config.js` se versiona por contenido, así que la URL cambia sola; si Cloudflare lo tiene en caché, ver #180. Rollback: volver al valor anterior y reinstalar.

Este cambio no altera lo que ve el público: con el valor por defecto, la portada queda igual.

## Bloques por modo en el HTML (regla del dueño, 06/12/2026: en «original» la portada no cambia)
Todo lo que solo existe en modo «filtro» (botones nuevos, sección «Escribinos», widget, su CSS y JS) va entre marcas en líneas propias:

```html
<!-- mp-cta:filtro -->
...solo en modo filtro...
<!-- /mp-cta -->
<!-- mp-cta:original -->
...solo en modo original (lo que el filtro reemplaza: botón flotante, botones actuales)...
<!-- /mp-cta -->
```

`instalar.sh` deja solo los bloques del modo elegido y quita las marcas, así que en «original» el HTML instalado es el de siempre, sin rastro del modo «filtro». Un bloque sin cerrar, anidado o con otro nombre aborta la instalación. El CSS y el JS propios del modo «filtro» van en archivos aparte, enlazados solo desde un bloque `filtro`. Cada PR de frontend lleva una prueba que compara el HTML resuelto en «original» con el actual.

## Qué cambia en modo «filtro» (#476, #479)
- Hero: «Cotizá online» (a `#cotizar`) y «Escribinos» (a `#escribinos`) en lugar de «Cotizá tu pedido» y «Ver productos».
- Sección «Escribinos» (formulario corto a `POST /api/consultas`, funciona sin JavaScript), con su CSS en `assets/css/escribinos.css`.
- **Sin ningún acceso directo a WhatsApp**: no están el botón flotante, la fila de contacto ni el botón de la pantalla de éxito; los mensajes de error del formulario apuntan a «Escribinos». El número se entrega después del filtro (#477).
- No cambia, porque es estructura de datos para buscadores: el teléfono del JSON-LD, el texto «Escribinos por WhatsApp o vía mail» de Contacto y la frase de la pantalla de éxito sobre WhatsApp. Si el dueño quiere ocultarlos también en «filtro», se agrega como bloques `filtro`.

Garantía de «original»: `tests/frontend/test_cta_modos.py` resuelve el HTML con el mismo awk del instalador y compara su SHA-256 con el de la portada de antes del modo. Cambiar a propósito la portada «original» obliga a actualizar esa huella en el mismo PR.
