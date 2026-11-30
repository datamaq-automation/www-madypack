# Medición con Google Tag Manager: guía para marketing

Estado: 30/11/2026. Vale para `madypack.com.ar`. Lo que el sitio manda y cómo se arma el contenedor de GTM.

## 1. Cómo funciona el sitio

- Solo se mide con consentimiento del visitante (el aviso de cookies) y solo en los dominios de la lista de la
  configuración (`madypack.com.ar` y `www`).
- El sitio empuja cada evento al **dataLayer** de GTM, con una lista blanca de campos. Ningún dato personal (nombre,
  correo, celular, CUIT, IP) sale del sitio hacia la medición.
- `generate_lead` se registra **solo después de que el servidor confirma** que la cotización quedó guardada. Si el
  formulario está vacío, tiene errores o el servidor rechaza el envío, no se registra nada.

## 2. Eventos

| Evento (nombre en el dataLayer) | Cuándo sale | Variables que trae |
|---|---|---|
| `generate_lead` | Cotización enviada y confirmada por el servidor (**la única conversión del formulario**) | `transaction_id` (id de la cotización), `value` (ARS sin IVA, solo si hay precio), `currency` (`ARS`, solo con `value`), `content_name` ("Cotización web"), `form_name` ("cotizacion"), `cantidad_items` (cantidad de tipos de bolsa), `tiene_precio` (sí/no) |
| `form_submit_attempt` | Cada clic en "Enviar", después de quitar las líneas vacías, aunque después falle | `form_name`, `cantidad_items` |
| `generate_lead_error` | El envío falló: el servidor rechazó la cotización o no hubo respuesta | `form_name`, `motivo` (`rechazo_servidor` o `error_de_red`) |
| `click_whatsapp` | Clic en cualquier botón de WhatsApp | `ubicacion` (flotante, o la sección donde está el botón) |
| `file_download` | Clic en el catálogo PDF | `file_name` (catalogo-madypack.pdf), `content_name` ("Catálogo PDF") |

Notas:
- `form_submit_attempt` y `generate_lead_error` van solo a GA4 y al dataLayer. **No son conversiones**: no se
  configuran en Google Ads ni en Meta.
- `transaction_id` llega en cada cotización confirmada. `value` y `currency` llegan solo si el servidor calculó un
  valor; si no hay precio, el evento sale sin ellos.
- Ningún evento trae nombre, correo, teléfono ni CUIT.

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
4. Hacer clic en WhatsApp o en el catálogo: debe aparecer el evento correspondiente en la lista.
5. Para el formulario: completar y enviar una cotización de prueba. `generate_lead` aparece **solo** si el envío fue
   confirmado. Probar también con el formulario vacío: no debe aparecer nada.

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
  la bandera `envioDirecto` del código. Por defecto está encendida (el sitio envía directo). Apagarla es un cambio de
  configuración que hace el equipo técnico.
- Mientras la bandera esté encendida, **no crear etiquetas de conversión en GTM** para `generate_lead`: las
  conversiones ya salen directo desde el sitio.
- Antes de publicar un cambio en GTM, revisar en la vista previa que cada evento aparezca una sola vez por plataforma.

## 8. Qué hacer si no aparece `generate_lead`

Regla de base: `generate_lead` sale **solo** cuando el servidor confirma la cotización. Si el formulario se envió y el
evento no apareció, el envío no llegó al servidor o el servidor lo rechazó. Un clic en "Enviar" deja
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
4. Si la respuesta es 200 con `"ok": true` y el evento no aparece, el problema está en GTM (activador o vista previa).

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
