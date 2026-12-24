# Medición con Google Tag Manager: guía para marketing

Estado: 07/12/2026. Vale para `madypack.com.ar`. Lo que el sitio manda y cómo se arma el contenedor de GTM.

## Decisión del 07/12/2026: medición solo por GTM

Decidido por el dueño, acordado con marketing: **el sitio carga solo el contenedor de GTM**, después del consentimiento,
y empuja los eventos al dataLayer. **Las etiquetas de GA4, Google Ads y Meta las crea y administra marketing dentro de GTM.**
Las cargas directas de `gtag` (GA4 y Ads) y del píxel de Meta se retiran del sitio para no duplicar datos.

Estado del retiro:

- **Paso A (configuración, no autorizado todavía):** vaciar en el `instalar.env` de producción los IDs directos
  (`MADY_GA4`, `MADY_GOOGLE_ADS`, `MADY_ADS_CONVERSION`, `MADY_ADS_CONVERSION_FORMULARIO`, `MADY_META_PIXEL`) y dejar `MADY_GTM`.
  El dueño lo dejó para más adelante; hasta que se autorice, no se hace.
- **Paso B (código, con PR aparte y la autorización de frontend del dueño):** borrar en el código la carga directa y el envío
  directo. Queda solo GTM, Consent Mode y el dataLayer.

La secuencia, sin hueco ni doble conteo, está en #420: marketing publica las etiquetas en GTM con un activador por el evento
del dataLayer, después se retira la carga directa (paso A) y se verifica en la vista previa de GTM.

## Estado de producción (07/12/2026)

- **Hoy producción envía directo y también al dataLayer de GTM, así que cada evento se cuenta dos veces** si hay etiquetas
  de GA4, Meta o Ads en GTM. Lo verificó la orquestadora con `curl -4` a `madypack.com.ar/assets/js/medicion-config.js`:
  sirve los IDs directos (GA4, píxel, Ads con sus dos etiquetas) y `gtm: GTM-WGDHKRW8`. La bandera `envioDirecto` queda
  en su valor por defecto (`true`).
- Por eso, hasta el paso A, **no crear etiquetas de conversión en GTM** sin revisar antes el doble conteo (sección 8).
- La sección 0 (solución provisoria) es de antes del release con el arreglo de #415, que ya está en producción desde
  `1ea63fe`. Se conserva como referencia; no hace falta armarla.

## Estado anterior (30/11/2026), reemplazado


**Hasta el release que incluya el arreglo de #415, producción (versión 4573738, del 20/11) NO emite `generate_lead`,
`click_whatsapp` ni `file_download`.** Un stub en `index.html` pisa la función de medición (issue #416), así que el sitio
no envía ningún evento a GA4, Meta, Google Ads ni al dataLayer de GTM. Quien configure GTM **no debe esperar esos eventos
desde el sitio** mientras tanto. Los activadores que se armen con la sección 3 van a quedar sin datos hasta el release.

Mientras tanto, la solución provisoria es un activador de GTM que no depende del código del sitio (sección 0 abajo).
Hay que retirarla cuando salga el release, para no contar dos veces.

## 0. Solución provisoria en GTM (hasta el release con #415)

Sin tocar el sitio, se puede contar el envío exitoso mirando la pantalla de agradecimiento del formulario
(`#mp-success`, que en el HTML público arranca oculta y se muestra solo cuando el servidor confirma la cotización).

1. Crear un **activador** de tipo *Visibilidad del elemento* (*Element Visibility*):
   - Tipo de selección: *Selector CSS*, valor exacto `#mp-success` (el `div` de la pantalla de agradecimiento, que en
     producción arranca con `hidden` y se muestra solo cuando el servidor responde `ok: true`).
   - Marcar **Observar cambios del DOM** (*Observe DOM changes*).
   - *Activar en*: cuando el elemento sea visible, con **visibilidad mínima del 50 %**.
   - Marcar **Activar una vez por página** (*Once per page*).
2. Crear una **etiqueta** de GA4 con el evento `generate_lead` (o la conversión de Google Ads del formulario) y usar ese
   activador.
   **Esta vía no trae `transaction_id`, `value` ni `currency`**: la visibilidad de un elemento no entrega datos del
   pedido. La conversión queda sin valor y sin identificador de transacción.
3. Reglas de uso:
   - Solo dispara con envío exitoso: la pantalla de agradecimiento se muestra únicamente cuando el servidor responde
     `ok: true`.
   - Una vez por carga de página. Si la persona pulsa "Nueva cotización" y envía otra vez sin recargar, no vuelve a contar.
   - Cada prueba envía una cotización real: avisar a ventas antes de probar.
4. **Retirar esta solución cuando salga el release con #415**: pausar o borrar el activador y las etiquetas que lo usan.
   Si se deja, el mismo envío se cuenta dos veces (desde el sitio y desde GTM).
5. Verificar en la vista previa de GTM con una cotización de prueba: debe aparecer el activador una sola vez.

## 1. Cómo funciona el sitio

- Solo se mide con consentimiento del visitante (el aviso de cookies) y solo en los dominios de la lista de la
  configuración (`madypack.com.ar` y `www`).
- Cuando el sitio mide (a partir del release con el arreglo de #415), empuja cada evento al **dataLayer** de GTM, con una
  lista blanca de campos. Los eventos no llevan nombre, correo, celular, CUIT ni IP.
- El contenedor de GTM (se configura fuera del repo) sí lee el correo del formulario (`#mp-email`) y lo envía con
  hash SHA-256 a Google Ads y Google Analytics, solo con consentimiento (decisiones del dueño del 14/12 y 15/12/2026).
  La política publicada hoy informa solo el envío a Google Ads (pendiente en #57).
- `generate_lead` se registra **solo después de que el servidor confirma** que la cotización quedó guardada. Si el
  formulario está vacío, tiene errores o el servidor rechaza el envío, no se registra nada.

## 2. Eventos

Los eventos de esta tabla describen lo que el sitio emitirá **a partir del release con #415**. Hoy no llegan desde
producción (ver *Estado de producción*).

| Evento (nombre en el dataLayer) | Cuándo sale | Variables que trae |
|---|---|---|
| `generate_lead` | Cotización enviada y confirmada por el servidor (**la única conversión del formulario**) | `transaction_id` (id de la cotización), `value` (ARS sin IVA, solo si hay precio), `currency` (`ARS`, solo con `value`), `content_name` ("Cotización web"), `form_name` ("cotizacion"), `cantidad_items` (cantidad de tipos de bolsa), `tiene_precio` (sí/no) |
| `form_submit_attempt` | Cada clic en "Enviar", después de quitar las líneas vacías, aunque después falle | `form_name`, `cantidad_items` |
| `generate_lead_error` | El envío falló: el servidor rechazó la cotización o no hubo respuesta | `form_name`, `motivo` (`rechazo_servidor` o `error_de_red`) |
| `click_whatsapp` | Clic en cualquier botón de WhatsApp | `ubicacion` (flotante, o la sección donde está el botón) |
| `file_download` | Clic en el catálogo PDF | `file_name` (catalogo-madypack.pdf), `content_name` ("Catálogo PDF") |
| `whatsapp_madybot` | Clic en el enlace de WhatsApp de ventas que MadyBot manda al derivar (con consentimiento) | `motivo` (`precio_con_datos`, `fuera_de_catalogo`, `sin_precio`, `no_entiende`, `pedido_cliente`, o `desconocido`). Solo GA4 y dataLayer; **no es conversión** hasta que marketing la configure en GTM como conversión de Google Ads |

Notas:
- `form_submit_attempt` y `generate_lead_error` van solo a GA4 y al dataLayer. **No son conversiones**: no se
  configuran en Google Ads ni en Meta.
- `transaction_id` llega en cada cotización confirmada. `value` y `currency` llegan solo si el servidor calculó un
  valor; si no hay precio, el evento sale sin ellos.
- Ningún evento trae nombre, correo, teléfono ni CUIT. El correo con hash que agrega GTM está descripto en la sección 1.

## 3. Armar los activadores en GTM

1. En GTM, crear un **activador** de tipo *Evento personalizado*.
2. Nombre del evento: `generate_lead` (o `click_whatsapp`, o `file_download`). Debe coincidir exacto, en minúsculas.
3. Para usar los datos del evento, crear **variables de capa de datos** (tipo *Variable de capa de datos*) con estos
   nombres exactos: `transaction_id`, `value`, `currency`, `ubicacion`, `file_name`, `content_name`.
4. Cada etiqueta (GA4, Google Ads, Meta) usa el activador que corresponde al evento.

## 4. Cómo probar

1. Abrir `madypack.com.ar/?probar-medicion=1` (fuerza la medición también fuera de los dominios de prueba).
2. Aceptar el aviso de cookies. Sin aceptar, no sale nada.
3. En GTM, abrir **Vista previa** (*Preview*) e ingresar la misma URL.
4. Hacer clic en WhatsApp o en el catálogo: debe aparecer el evento correspondiente en la lista. **Hoy, en producción,
   no aparece** (issue #416); solo a partir del release con #415.
5. Para el formulario: completar y enviar una cotización de prueba. `generate_lead` aparece **solo** si el envío fue
   confirmado (a partir del release con #415; hasta entonces, usar la solución provisoria de la sección 0). Probar también
   con el formulario vacío: no debe aparecer nada.

## 5. Qué registrar en GA4

En GA4, *Administrar → Definiciones de datos → Dimensiones personalizadas*, crear una dimensión con **ámbito de evento**
por cada parámetro que se quiera ver en los informes:

| Nombre de la dimensión | Parámetro del evento | Eventos en los que sale |
|---|---|---|
| Formulario | `form_name` | `generate_lead`, `form_submit_attempt`, `generate_lead_error` |
| Cantidad de tipos de bolsa | `cantidad_items` | `generate_lead`, `form_submit_attempt` |
| Tiene precio | `tiene_precio` | `generate_lead` |
| Motivo del error | `motivo` | `generate_lead_error` |

Marcar como **conversiones** en GA4 solo `generate_lead`. Los demás eventos sirven para medir fricción, no para pujar.

## 6. Límites de la prueba

La prueba ejecuta `medicion.js` con Node y un DOM simulado. El bloque en línea de `index.html` (validación, `fetch`,
mensajes) **no se ejecuta en un navegador en CI**: su orden de llamadas se verifica en el texto y el resto se prueba
con el smoke manual de la sección 4. No se agregó jsdom ni ninguna dependencia nueva.

## 7. Regla anti-duplicación (muy importante)

Un mismo evento no puede contarse dos veces. Hay dos formas de enviar: directo desde el sitio (GA4, Meta, Ads) o desde
GTM (con sus etiquetas). **Elegir una sola para cada plataforma.**

- Si las etiquetas de GA4, Meta o Ads están en GTM, el sitio no debe enviar directo a esa plataforma. Eso lo controla
  la bandera `envioDirecto` del código. Por defecto está encendida (en el código, el sitio envía directo; hoy, por el
  stub de #416, no envía). Apagarla es un cambio de
  configuración que hace el equipo técnico.
- Mientras la bandera esté encendida y el release con #415 esté publicado, **no crear etiquetas de conversión en GTM**
  para `generate_lead`: las conversiones ya salen directo desde el sitio. Hasta ese release, la única fuente de
  `generate_lead` es la solución provisoria de la sección 0.
- Antes de publicar un cambio en GTM, revisar en la vista previa que cada evento aparezca una sola vez por plataforma.

## 8. Qué hacer si no aparece `generate_lead`

Regla de base: `generate_lead` sale **solo** cuando el servidor confirma la cotización. Si el formulario se envió y el
evento no apareció, el envío no llegó al servidor o el servidor lo rechazó. **Antes de revisar nada, mirar el estado de
producción:** hasta el release con #415, el sitio no emite el evento aunque el servidor responda 200 (issue #416). Un clic en "Enviar" deja
`gtm.formSubmit` en GTM, según el comportamiento habitual de GTM (es el evento de GTM, no el de la cotización): verlo no quiere decir que la cotización se guardó.

### Causas, de la más probable a la menos probable

| # | Causa | Qué se ve en pantalla | Cómo confirmarla |
|---|---|---|---|
| 1 | Validación del cliente: faltan campos o hay datos inválidos | Un mensaje debajo del campo | No hay llamada al servidor |
| 2 | Pedido por debajo del mínimo: menos de 1.000 unidades en total | "El pedido mínimo es de 1.000 unidades en total…" | Sumar las cantidades de todas las líneas |
| 3 | Casilla de verificación sin marcar (Turnstile) | "Confirmá que no sos un robot…" arriba del botón | Marcar la casilla y volver a enviar |
| 4 | El servidor responde `ok: false` (rechazo general) | "No pudimos enviar tu solicitud…" | Red → la respuesta del envío |
| 5 | Límite por hora por IP: respuesta 429 | El mismo mensaje de error | Red → código 429 |
| 6 | Origen no permitido: respuesta 403 | El mismo mensaje de error | Red → código 403 |
| 7 | Datos rechazados por el servidor: respuesta 422 | El mismo mensaje de error | Red → código 422 |

**Advertencia importante:** las pruebas repetidas desde la **misma IP** disparan el límite por hora (causa 5). Después de
varios envíos de prueba, el sitio rechaza los siguientes aunque estén bien. Hacer las pruebas desde una sola vez, y si hace
falta, esperar la hora o probar desde otra red.

### Cómo ver el mensaje y la respuesta, sin enviar nada nuevo

1. Abrir `madypack.com.ar/?probar-medicion=1` y las **Herramientas de desarrollo** (F12).
2. Pestaña **Consola**: con `?probar-medicion=1` aparece una línea que dice por qué no se envió el evento
   (sin consentimiento, evento desconocido, sin GTM, dominio no permitido).
3. Pestaña **Red** (*Network*): al enviar el formulario, buscar la solicitud de tipo POST. Su **código de estado** (200, 403,
   422, 429) y su respuesta dicen qué pasó. Mirar sin enviar de nuevo: solo leer lo que ya salió.
4. Si la respuesta es 200 con `"ok": true` y el evento no aparece, hoy la causa es el stub de #416 (ver *Estado de
   producción*), no GTM. A partir del release con #415, la causa pasa a ser el activador o la vista previa.

## 9. Depuración en la consola (para el equipo)

Se activa de dos formas, y en uso normal no escribe nada:

- Agregar `?probar-medicion=1` a la URL (para marketing, el camino recomendado).
- En la consola del navegador, ejecutar `localStorage.setItem('mp-debug', '1')` y recargar. Para apagarla,
  `localStorage.removeItem('mp-debug')`.

Cada línea empieza con `[madypack]`, seguido de la etapa y de un objeto JSON con los campos permitidos. Ejemplo de salida
(datos sintéticos, recortada para que entre en la página):

```text
[madypack] validacion {"campo":"mp-email","motivo":"campo con error"}
[madypack] minimo {"motivo":"menos de 1.000 unidades en total","unidades":640}
[madypack] verificacion {"motivo":"casilla de verificación sin marcar"}
[madypack] respuesta {"codigo":429,"ok":false,"errores":["limite"]}
[madypack] no_envia {"evento":"pedido","motivo":"sin consentimiento: el visitante no aceptó la medición (o todavía no respondió e"}
[madypack] datalayer {"evento":"generate_lead","campos":["transaction_id","value","currency","content_name"]}
```

**Regla de privacidad:** la depuración nunca escribe nombres, correos, celulares, empresas ni valores de campos. Solo pasan
claves de una lista fija (motivo, evento, campo, código de estado, y los campos del dataLayer). Un texto que contenga
un "@" se descarta. La prueba del repositorio lo verifica.

Etapas: `validacion`, `minimo`, `verificacion`, `respuesta`, `red` (formulario); `no_envia`, `sin_medicion`,
`sin_datalayer`, `datalayer`, `error` (medición).

Esto llega a producción solo con el próximo release desde `develop`. Hasta entonces, la consola no muestra estas líneas.

## 10. Qué falta decidir

Pendiente de marketing: decidir si las conversiones de Ads y Meta salen solo desde el sitio (recomendado hoy) o
se mueven a GTM. Hasta entonces, no crear etiquetas de conversión en GTM para generate_lead.
