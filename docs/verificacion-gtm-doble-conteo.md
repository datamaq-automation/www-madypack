# Verificar el doble conteo de GTM (15 minutos)

Para: el dueño o la agencia (El Maizal). Relacionado con #182. Sin datos personales: no hace falta cargar un pedido real, alcanza con un formulario de prueba con datos ficticios.

## Qué se está revisando
El sitio manda los mismos eventos por dos caminos:
1. **Directo**, con `gtag()` a GA4 (`GT-TQKCXB9B`) y a Google Ads (`AW-18011221976`), desde `medicion.js`.
2. **Por el dataLayer**, para que GTM los vea (`medicion.js`, función `mpTrack`).

Si una etiqueta **dentro de GTM** vuelve a contar lo que ya cuenta el camino directo, cada cotización o clic se cuenta dos veces. Ese es el doble conteo.

## Eventos que llegan al dataLayer
| Evento en dataLayer | Qué es | Equivalente directo |
|---|---|---|
| `generate_lead` | Envío de cotización | GA4 `generate_lead` + Ads `conversion` (etiqueta del formulario) |
| `click_whatsapp` | Clic en WhatsApp | GA4 `click_whatsapp` + Ads `conversion` (etiqueta de WhatsApp) |
| `file_download` | Descarga del catálogo PDF | GA4 `file_download` |

Campos que pasan al dataLayer (lista blanca): `transaction_id`, `value`, `currency`, `content_name`, `file_name`, `ubicacion`. Ningún dato personal.

Nota: el Ads `conversion` **no** pasa por el dataLayer. Va solo por el camino directo. Por eso no puede duplicarse desde el dataLayer, salvo que GTM tenga una etiqueta de Ads disparada por `generate_lead` o `click_whatsapp`.

## Antes de empezar: dos datos que se contradicen
- `docs/release-produccion.md:48-50` dice que `MADY_GTM` está **comentada** (GTM apagado) y que "el contenedor ya carga una sola etiqueta Google" (`AW-18011221976` y `GT-TQKCXB9B`).
- #182 dice que `MADY_GTM=GTM-WGDHKRW8` **ya está** en `/etc/madypack/instalar.env`.

Antes de verificar, confirmar en el servidor (solo lectura, sin mostrar valores) cuál es el estado real, y en GTM, en la pestaña **Etiquetas**, qué etiquetas de Google existen dentro del contenedor. Si GTM no carga en producción, el doble conteo no ocurre hoy, pero aparecerá al activarlo.

## Pasos
1. Abrir GTM (contenedor GTM-WGDHKRW8) y tocar **Vista previa** (Preview). Poner la URL de `https://madypack.com.ar/` (o staging si el trackeo está activo allí).
2. En una ventana de incógnito, entrar al sitio, **aceptar** las cookies y ver que aparezca el panel de GTM.
3. Hacer un **clic en WhatsApp** (cualquier botón). En el panel de GTM, en la lista de eventos, buscar `click_whatsapp`.
4. Enviar el **formulario de cotización** con datos ficticios. Buscar `generate_lead`.
5. Para cada evento, abrir la pestaña **Etiquetas disparadas** (Tags Fired) y anotar **qué etiquetas se dispararon**. Buscar específicamente:
   - Etiquetas de **GA4 Evento** (no de configuración) con disparador `generate_lead` o `click_whatsapp`.
   - Etiquetas de **Google Ads** (conversión) con disparador `generate_lead` o `click_whatsapp`.
   - Etiquetas de **GA4 Configuración** con ID `GT-TQKCXB9B` disparadas por "Todas las páginas" (un segundo `page_view` sería doble conteo de visitas).
   - Etiquetas de **Meta Pixel** con disparador de eventos personalizados (un segundo `Lead` o `Contact` sería doble conteo).
6. Repetir el paso 4 **dos veces** (dos envíos de prueba). Verificar que cada evento se ve una sola vez en el panel de Vista previa.
7. Abrir **GA4 > DebugView** (con la extensión de depuración, o el parámetro `debug_mode`) en otra pestaña y contar cuántas veces aparece `generate_lead`. Debe ser **una** por envío.

## Resultado
| Lo que se ve | Conclusión |
|---|---|
| Ninguna etiqueta de GTM dispara con `generate_lead` ni `click_whatsapp` | **Sin doble conteo.** Los datos llegan por el camino directo. |
| Una etiqueta de GA4 Evento o de Ads dispara con esos eventos | **Doble conteo.** Quitar la etiqueta de GTM o su disparador. El camino directo queda como fuente. |
| `generate_lead` aparece **dos veces** en DebugView | Revisar si hay una etiqueta de GTM duplicada y si el push de `gtag` al dataLayer cuenta el evento de nuevo. Decidir con la agencia. |
| Etiqueta de GA4 Configuración `GT-TQKCXB9B` dentro de GTM | **Doble `page_view`.** Quitarla de GTM: el sitio ya la carga directo. |

## Qué no revisar
- El `<noscript>` de GTM: no está, a propósito (no carga sin consentimiento). Test en `backend/tests/frontend/test_medicion.py`.
- Consent Mode v2: ya está en el sitio; la verificación de estado por defecto `denied` es el punto 5 de #182.

## Para registrar el resultado
Anotar en #182: fecha, quién la hizo, las etiquetas que dispararon y la conclusión de la tabla. No pegar capturas con datos personales.
