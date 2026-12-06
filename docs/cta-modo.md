# Filtro del CTA del sitio (épica #474, #475)

Decisión del dueño (06/12/2026): una variable **booleana** define cómo se presenta el contacto. Nombre: `MADY_CTA_FILTRO` (instalador) y `CTA_FILTRO` (backend).

| Valor | Canal principal | WhatsApp |
|---|---|---|
| `false` (**por defecto**; vacío o ausente también) | WhatsApp, el sitio actual (decisión 23/11, #397) | Visible, por `/api/whatsapp` |
| `true` | «Escribinos» (correo) y el asistente (#448) | Se entrega recién tras pasar el filtro (criterios: #480) |

## Dónde vive (opción A de #475)
- `MADY_CTA_FILTRO` en `instalar.env`: solo `true` o `false` en minúsculas; vacío o ausente = `false`; cualquier otro valor aborta la instalación sin activar nada.
- `instalar.sh` reemplaza `__CTA_FILTRO__` en `frontend/assets/js/formulario-config.js`. Staging y producción pueden diferir.
- **Único punto de lectura en el frontend:** ese archivo (solo la cadena exacta `true` activa el filtro) publica `window.MP_CTA_FILTRO` (booleano) y `<html data-cta-filtro="true|false">` antes de pintar. El resto del JS y el CSS solo leen eso.
- La lectura del backend (`CTA_FILTRO`, envío del WhatsApp por correo) se agrega en #477.

## Cambiar el valor
Reinstalar el release con el valor nuevo. `formulario-config.js` se versiona por contenido, así que la URL cambia sola; si Cloudflare lo tiene en caché, ver #180. Rollback: volver al valor anterior y reinstalar.

Este cambio no altera lo que ve el público: con el valor por defecto, la portada queda igual.
