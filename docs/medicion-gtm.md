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
| `generate_lead` | Cotización enviada y confirmada por el servidor | `transaction_id` (id de la cotización), `value` (ARS sin IVA, solo si hay precio), `currency` (`ARS`, solo con `value`), `content_name` ("Cotización web") |
| `click_whatsapp` | Clic en cualquier botón de WhatsApp | `ubicacion` (flotante, o la sección donde está el botón) |
| `file_download` | Clic en el catálogo PDF | `file_name` (catalogo-madypack.pdf), `content_name` ("Catálogo PDF") |

Notas:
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

## 5. Regla anti-duplicación (muy importante)

Un mismo evento no puede contarse dos veces. Hay dos formas de enviar: directo desde el sitio (GA4, Meta, Ads) o desde
GTM (con sus etiquetas). **Elegir una sola para cada plataforma.**

- Si las etiquetas de GA4, Meta o Ads están en GTM, el sitio no debe enviar directo a esa plataforma. Eso lo controla
  la bandera `envioDirecto` del código. Por defecto está encendida (el sitio envía directo). Apagarla es un cambio de
  configuración que hace el equipo técnico.
- Mientras la bandera esté encendida, **no crear etiquetas de conversión en GTM** para `generate_lead`: las
  conversiones ya salen directo desde el sitio.
- Antes de publicar un cambio en GTM, revisar en la vista previa que cada evento aparezca una sola vez por plataforma.

## 6. Qué falta decidir

El equipo técnico preparó opciones para la bandera de envío directo, un evento de intento de envío y parámetros más
descriptivos del evento. Marketing decide cuál medir y desde dónde (GTM o sitio) antes de crear etiquetas nuevas.
