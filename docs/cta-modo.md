# Filtro del CTA del sitio (épica #474, #475)

Decisión del dueño (06/12/2026): una variable **booleana** define cómo se presenta el contacto. Nombre: `MADY_CTA_ASISTIDO` (instalador) y `IS_CTA_ASISTIDO` (backend). Modos: **directo** (`false`, el sitio actual) y **asistido** (`true`, Escribinos y el asistente).

**Migración desde los nombres viejos (opción A del dueño, 06/12/2026):** `MADY_CTA_FILTRO` y `CTA_FILTRO` se siguen aceptando como alias: si falta el nombre nuevo se usa el viejo con un aviso (stderr del instalador, log del backend); si están los dos con valores distintos, la instalación aborta y el backend no arranca. El instalador acepta también los marcadores viejos `mp-cta:original` (= directo) y `mp-cta:filtro` (= asistido) y el comodín `__CTA_FILTRO__`, mientras se migran `frontend/` (PR aparte, con autorización del dueño) y los `instalar.env` y `.env` de staging y producción. Los alias se quitan cuando ningún entorno los use.

| Valor | Canal principal | WhatsApp |
|---|---|---|
| `false` (**por defecto**; vacío o ausente también) | WhatsApp, el sitio actual (decisión 23/11, #397) | Visible, por `/api/whatsapp` |
| `true` | «Escribinos» (correo) y el asistente (#448) | Se entrega recién tras pasar el filtro (criterios: #480) |

## Dónde vive (opción A de #475)
- `MADY_CTA_ASISTIDO` en `instalar.env`: solo `true` o `false` en minúsculas; vacío o ausente = `false`; cualquier otro valor aborta la instalación sin activar nada.
- `instalar.sh` reemplaza `__CTA_FILTRO__` en `frontend/assets/js/formulario-config.js`. Staging y producción pueden diferir.
- **Único punto de lectura en el frontend:** ese archivo (solo la cadena exacta `true` activa el filtro) publica `window.MP_CTA_FILTRO` (booleano) y `<html data-cta-filtro="true|false">` antes de pintar. El resto del JS y el CSS solo leen eso.
- La lectura del backend (`IS_CTA_ASISTIDO`, envío del WhatsApp por correo) se agrega en #477.

## Cambiar el valor
Reinstalar el release con el valor nuevo. `formulario-config.js` se versiona por contenido, así que la URL cambia sola; si Cloudflare lo tiene en caché, ver #180. Rollback: volver al valor anterior y reinstalar.

Este cambio no altera lo que ve el público: con el valor por defecto, la portada queda igual.

## Bloques por modo en el HTML (regla del dueño, 06/12/2026: en «original» la portada no cambia)
Todo lo que solo existe con `MADY_CTA_ASISTIDO=true` (botones nuevos, sección «Escribinos», widget, su CSS y JS) va entre marcas en líneas propias:

```html
<!-- mp-cta:filtro -->
...solo con MADY_CTA_ASISTIDO=true...
<!-- /mp-cta -->
<!-- mp-cta:original -->
...solo con MADY_CTA_ASISTIDO=false (lo que el filtro reemplaza: botón flotante, botones actuales)...
<!-- /mp-cta -->
```

`instalar.sh` deja solo los bloques del valor elegido (las marcas `original` y `filtro` son internas: false y true) y quita las marcas, así que en «original» el HTML instalado es el de siempre, sin rastro del modo «filtro». Un bloque sin cerrar, anidado o con otro nombre aborta la instalación. El CSS y el JS propios del modo «filtro» van en archivos aparte, enlazados solo desde un bloque `filtro`. Cada PR de frontend lleva una prueba que compara el HTML resuelto en «original» con el actual.

## Qué cambia con `MADY_CTA_ASISTIDO=true` (#476, #479)
- Hero: «Cotizá online» (a `#escribinos`; abre el asistente si está encendido) y «Escribinos» (a `#escribinos`) en lugar de «Cotizá tu pedido» y «Ver productos».
- Formulario «Pedí tu cotización» (`#cotizar`): con el filtro queda en el HTML pero `hidden` (decisión del dueño, 06/12/2026, opción A): «Escribinos» es el único formulario más el asistente. Las cards del catálogo enlazan a `#escribinos`. Con `false` nada cambia.
- Sección «Escribinos» (formulario corto a `POST /api/consultas`, funciona sin JavaScript), con su CSS en `assets/css/escribinos.css`.
- **Sin ningún acceso directo a WhatsApp**: no están el botón flotante, la fila de contacto ni el botón de la pantalla de éxito; los mensajes de error del formulario apuntan a «Escribinos». El número se entrega después del filtro (#477).
- No cambia, porque es estructura de datos para buscadores: el teléfono del JSON-LD, el texto «Escribinos por WhatsApp o vía mail» de Contacto y la frase de la pantalla de éxito sobre WhatsApp. Si el dueño quiere ocultarlos también en «filtro», se agrega como bloques `filtro`.

Garantía de `false`: `tests/frontend/test_cta_modos.py` resuelve el HTML con el mismo awk del instalador y compara su SHA-256 con el de la portada de antes del modo. Cambiar a propósito la portada «original» obliga a actualizar esa huella en el mismo PR.

## Entrega del WhatsApp por correo (#477, criterio de #480: opción A)
- Backend: `IS_CTA_ASISTIDO` (booleano: solo `true` o `false` en minúsculas; vacío o ausente = `false`; debe coincidir con `MADY_CTA_ASISTIDO`; cualquier otro valor hace fallar el arranque) y `MAIL_WHATSAPP_CONSULTAS` (apagado por defecto).
- Solo si `CTA_ASISTIDO=true` **y** `MAIL_WHATSAPP_CONSULTAS=true`, la consulta de «Escribinos» (`POST /api/consultas`) que pasa el filtro recibe un correo con el enlace de WhatsApp. El filtro de la opción A es lo que el endpoint ya exige: nombre, e-mail válido y mensaje («qué necesita»), más las protecciones de siempre (antispam, tiempo, Turnstile, límites por hora y por dirección). Una consulta inválida no recibe nada.
- El correo no repite el mensaje ni los datos del cliente. Sale por el mismo carril que la confirmación (`estado_confirmacion`, reintentos y `reenviar_pendientes`, que respeta el interruptor y el canal).
- Sin cambio con los valores por defecto: a las consultas no se les envía nada; el formulario de cotización conserva su confirmación.
- Pendiente (frontend, otro PR): campos explícitos «tipo de bolsa» y «cantidad aproximada» en «Escribinos»; hoy esa información viaja en el mensaje.
- Pendiente del dueño: aprobar el texto del correo («Recibimos tu consulta · MadyPack») antes de encender `MAIL_WHATSAPP_CONSULTAS`.

## Qué necesita el cliente en «Escribinos» (`CTA_ASISTIDO=true`, #480 opción A)
Con el filtro activo el formulario pide **Tipo de bolsa*** (ayuda «Por ejemplo: kraft con manija, 24 x 32 cm.») y **Cantidad aproximada*** (ayuda «Por ejemplo: 3000 unidades.»), además de nombre, e-mail y mensaje. El backend las valida en `validar_consulta` cuando `CTA_ASISTIDO=true` (tipo no vacío; cantidad con al menos un número) y las antepone al mensaje guardado («Tipo de bolsa: …\nCantidad aproximada: …»), sin cambiar el esquema ni el export. Con `false` el formulario no existe en la portada y la API no las exige.

## `POST /api/consultas` solo existe con el filtro activo
Con `CTA_ASISTIDO=false` (el valor por defecto) la ruta de «Escribinos» no se monta y responde 404: el modo actual no suma superficie pública. Con `CTA_ASISTIDO=true` funciona como siempre. `/api/cotizaciones` no cambia en ningún modo.

## Verificación de la coincidencia de las dos variables
`scripts/verificar-sitio.sh` (y `desplegar-produccion.sh --verificar-despues`) compara, solo con lecturas públicas, lo que publica la página (`ctaFiltro` en `formulario-config.js`, es `MADY_CTA_ASISTIDO`) con lo que responde el backend a `GET /api/consultas` (405 = la ruta existe, `CTA_ASISTIDO=true`; 404 = no existe, `false`). Si difieren, falla con el motivo; si el sitio publicado es de un release anterior al filtro, lo informa y no compara. Lógica en `scripts/lib/coherencia-cta.sh`, con tests.
