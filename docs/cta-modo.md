# CTA del sitio: WhatsApp directo o Chatwoot (épica #474, #475; dueño, 12/12/2026)

Decisión del dueño (12/12/2026): una variable **booleana** define a dónde va el CTA. Nombre: `ES_WHATSAPP`, en `instalar.env` (instalador) y en el `.env` del backend. Significado: **`true`** (por defecto) = el CTA va a **WhatsApp directo**, el sitio actual; **`false`** = el CTA va a **Chatwoot** (chat widget), o es Chatwoot en caso de que sea falso. Donde abajo se dice «asistido» o «filtro» se habla del modo Chatwoot (`ES_WHATSAPP=false`); donde se dice «directo» o «original», del de WhatsApp (`ES_WHATSAPP=true`).

**Nombres viejos:** `MADY_CTA_ASISTIDO`, `IS_CTA_ASISTIDO`, `CTA_ASISTIDO`, `MADY_CTA_FILTRO` y `CTA_FILTRO` no se traducen. Si aparecen, el instalador o el arranque del backend fallan y nombran `ES_WHATSAPP`. No se traducen porque la traducción invertiría el valor sin que nadie lo note.

| Valor | Canal principal | WhatsApp |
|---|---|---|
| `true` (**por defecto**; vacío o ausente también) | WhatsApp, el sitio actual (decisión 23/11, #397) | Visible, por `/api/whatsapp` |
| `false` | Chatwoot (chat widget) y «Escribinos» (correo) con el asistente (#448) | Se entrega recién tras pasar el filtro (criterios: #480) |

## Dónde vive (opción A de #475)
- `ES_WHATSAPP` en `instalar.env`: solo `true` o `false` en minúsculas; vacío o ausente = `true`; cualquier otro valor aborta la instalación sin activar nada. Los nombres viejos abortan con el nuevo.
- `instalar.sh` reemplaza `__CTA_FILTRO__` en `frontend/assets/js/formulario-config.js`. Staging y producción pueden diferir.
- **Único punto de lectura en el frontend:** ese archivo (solo la cadena exacta `true` activa el modo Chatwoot, que es el inverso de `ES_WHATSAPP`) publica `window.MP_CTA_FILTRO` (booleano) y `<html data-cta-filtro="true|false">` antes de pintar. El resto del JS y el CSS solo leen eso.
- La lectura del backend (`ES_WHATSAPP`, envío del WhatsApp por correo) está en el `.env` del backend.

## Cambiar el valor
Reinstalar el release con el valor nuevo. `formulario-config.js` se versiona por contenido, así que la URL cambia sola; si Cloudflare lo tiene en caché, ver #180. Rollback: volver al valor anterior y reinstalar.

Este cambio no altera lo que ve el público: con el valor por defecto, la portada queda igual.

## Bloques por modo en el HTML (regla del dueño, 06/12/2026: en «original» la portada no cambia)
Todo lo que solo existe con `ES_WHATSAPP=false` (botones nuevos, sección «Escribinos», widget, su CSS y JS) va entre marcas en líneas propias:

```html
<!-- mp-cta:filtro -->
...solo con ES_WHATSAPP=false...
<!-- /mp-cta -->
<!-- mp-cta:original -->
...solo con ES_WHATSAPP=true (lo que el filtro reemplaza: botón flotante, botones actuales)...
<!-- /mp-cta -->
```

`instalar.sh` deja solo los bloques del valor elegido (las marcas `original` y `filtro` son internas: false y true) y quita las marcas, así que en «original» el HTML instalado es el de siempre, sin rastro del modo «filtro». Un bloque sin cerrar, anidado o con otro nombre aborta la instalación. El CSS y el JS propios del modo «filtro» van en archivos aparte, enlazados solo desde un bloque `filtro`. Cada PR de frontend lleva una prueba que compara el HTML resuelto en «original» con el actual.

## Qué cambia con `ES_WHATSAPP=false` (#476, #479)
- Hero: «Cotizá online» (a `#escribinos`; abre el asistente si está encendido) y «Escribinos» (a `#escribinos`) en lugar de «Cotizá tu pedido» y «Ver productos».
- Formulario «Pedí tu cotización» (`#cotizar`): con el filtro queda en el HTML pero `hidden` (decisión del dueño, 06/12/2026, opción A): «Escribinos» es el único formulario más el asistente. Las cards del catálogo enlazan a `#escribinos`. Con `false` nada cambia.
- Sección «Escribinos» (formulario corto a `POST /api/consultas`, funciona sin JavaScript), con su CSS en `assets/css/escribinos.css`.
- **Sin ningún acceso directo a WhatsApp**: no están el botón flotante, la fila de contacto ni el botón de la pantalla de éxito; los mensajes de error del formulario apuntan a «Escribinos». El número se entrega después del filtro (#477).
- No cambia, porque es estructura de datos para buscadores: el teléfono del JSON-LD, el texto «Escribinos por WhatsApp o vía mail» de Contacto y la frase de la pantalla de éxito sobre WhatsApp. Si el dueño quiere ocultarlos también en «filtro», se agrega como bloques `filtro`.

Garantía de `false`: `tests/frontend/test_cta_modos.py` resuelve el HTML con el mismo awk del instalador y compara su SHA-256 con el de la portada de antes del modo. Cambiar a propósito la portada «original» obliga a actualizar esa huella en el mismo PR.

## Entrega del WhatsApp por correo (#477, criterio de #480: opción A)
- Backend: `ES_WHATSAPP` (booleano: solo `true` o `false` en minúsculas; vacío o ausente = `true`; debe coincidir con `ES_WHATSAPP` del instalador; cualquier otro valor hace fallar el arranque) y `MAIL_WHATSAPP_CONSULTAS` (apagado por defecto).
- Solo si `ES_WHATSAPP=false` **y** `MAIL_WHATSAPP_CONSULTAS=true`, la consulta de «Escribinos» (`POST /api/consultas`) que pasa el filtro recibe un correo con el enlace de WhatsApp. El filtro de la opción A es lo que el endpoint ya exige: nombre, e-mail válido y mensaje («qué necesita»), más las protecciones de siempre (antispam, tiempo, Turnstile, límites por hora y por dirección). Una consulta inválida no recibe nada.
- El correo no repite el mensaje ni los datos del cliente. Sale por el mismo carril que la confirmación (`estado_confirmacion`, reintentos y `reenviar_pendientes`, que respeta el interruptor y el canal).
- Sin cambio con los valores por defecto: a las consultas no se les envía nada; el formulario de cotización conserva su confirmación.
- Pendiente (frontend, otro PR): campos explícitos «tipo de bolsa» y «cantidad aproximada» en «Escribinos»; hoy esa información viaja en el mensaje.
- Pendiente del dueño: aprobar el texto del correo («Recibimos tu consulta · MadyPack») antes de encender `MAIL_WHATSAPP_CONSULTAS`.

## Qué necesita el cliente en «Escribinos» (`ES_WHATSAPP=false`, #480 opción A)
Con el filtro activo el formulario pide **Tipo de bolsa*** (ayuda «Por ejemplo: kraft con manija, 24 x 32 cm.») y **Cantidad aproximada*** (ayuda «Por ejemplo: 3000 unidades.»), además de nombre, e-mail y mensaje. El backend las valida en `validar_consulta` cuando `ES_WHATSAPP=false` (tipo no vacío; cantidad con al menos un número) y las antepone al mensaje guardado («Tipo de bolsa: …\nCantidad aproximada: …»), sin cambiar el esquema ni el export. Con `false` el formulario no existe en la portada y la API no las exige.

## `POST /api/consultas` se retiró (#124)
La ruta se borró en 9c687a0 al eliminar el formulario «Escribinos». Ya no responde en ningún modo (GET ni POST), así que no hay una lectura pública del backend con la que comparar el modo. `/api/cotizaciones` no cambia en ningún modo.

## Verificación de la coincidencia de las dos variables
`scripts/verificar-sitio.sh` (y `desplegar-produccion.sh --verificar-despues`) lee `ctaFiltro` o `ctaAsistido` en `formulario-config.js` (el inverso de `ES_WHATSAPP`) e informa el modo publicado. Como la ruta `GET /api/consultas` ya no existe, no compara con el backend: esa coincidencia queda sin verificar desde afuera. Si el sitio publicado es de un release anterior al filtro, lo informa. Un comodín `__CTA_*__` sin reemplazar sí es falla. Lógica en `scripts/lib/coherencia-cta.sh`, con tests en `tests/deploy/test_coherencia_cta.py`.
