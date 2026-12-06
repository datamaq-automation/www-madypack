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

## Entrega del WhatsApp por correo (#477, criterio de #480: opción A)
- Backend: `CTA_MODO` (`original` o `filtro`, debe coincidir con `MADY_CTA_MODO`; un valor inválido hace fallar el arranque) y `MAIL_WHATSAPP_CONSULTAS` (apagado por defecto).
- Solo si `CTA_MODO=filtro` **y** `MAIL_WHATSAPP_CONSULTAS=true`, la consulta de «Escribinos» (`POST /api/consultas`) que pasa el filtro recibe un correo con el enlace de WhatsApp. El filtro de la opción A es lo que el endpoint ya exige: nombre, e-mail válido y mensaje («qué necesita»), más las protecciones de siempre (antispam, tiempo, Turnstile, límites por hora y por dirección). Una consulta inválida no recibe nada.
- El correo no repite el mensaje ni los datos del cliente. Sale por el mismo carril que la confirmación (`estado_confirmacion`, reintentos y `reenviar_pendientes`, que respeta el interruptor y el canal).
- Sin cambio con los valores por defecto: a las consultas no se les envía nada; el formulario de cotización conserva su confirmación.
- Pendiente (frontend, otro PR): campos explícitos «tipo de bolsa» y «cantidad aproximada» en «Escribinos»; hoy esa información viaja en el mensaje.
- Pendiente del dueño: aprobar el texto del correo («Recibimos tu consulta · MadyPack») antes de encender `MAIL_WHATSAPP_CONSULTAS`.

## Qué necesita el cliente en «Escribinos» (modo filtro, #480 opción A)
En modo «filtro» el formulario pide **Tipo de bolsa*** (ayuda «Por ejemplo: kraft con manija, 24 x 32 cm.») y **Cantidad aproximada*** (ayuda «Por ejemplo: 3000 unidades.»), además de nombre, e-mail y mensaje. El backend las valida en `validar_consulta` cuando `CTA_MODO=filtro` (tipo no vacío; cantidad con al menos un número) y las antepone al mensaje guardado («Tipo de bolsa: …\nCantidad aproximada: …»), sin cambiar el esquema ni el export. En modo «original» el formulario no existe en la portada y la API no las exige.
