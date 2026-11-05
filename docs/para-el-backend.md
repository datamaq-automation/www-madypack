# MadyPack · Lo que necesita el front del backend

La carpeta `frontend/` del repo (rama `main`) es la **versión final y única del front**. Ya incluye todo lo que pidió el cliente: formulario con varios tipos de bolsa, WhatsApp flotante, catálogo, tarjetas de reseñas, y medición de Meta y Google con aviso de cookies. Antes de publicar, no hay que tocar nada del front.

---

## A. Imprescindible para migrar

### 1. Publicar `frontend/`

- Testing y staging tienen hoy versiones viejas. Hay que publicar `frontend/` tal cual está en el repo, primero en testing o staging (para revisarlo) y después en `madypack.com.ar`.
- Si se tocó algo del front directo en staging, que pase primero por el repo, así no se pisa.

### 2. Formulario de cotización

**Confirmado por el cliente: queda el formulario que está en el repo.** Lo que cambió respecto de lo que hay implementado en el backend es esto:

| Campo | Valores |
|---|---|
| `nombre` | obligatorio |
| `empresa` | opcional |
| `email` | obligatorio |
| `celular` | opcional; si viene, al menos 8 dígitos |
| `bolsas[i][papel]` | `Kraft marrón` · `Kraft blanco` |
| `bolsas[i][manija]` | `Con manija` · `Sin manija` |
| `bolsas[i][medida]` | `12 x 8 x 19 cm` · `12 x 8 x 26 cm` · `12 x 8 x 41 cm` · `16 x 10 x 24 cm` · `22 x 10 x 30 cm` · `22 x 10 x 41 cm` · `26 x 12 x 36 cm` · `28 x 16 x 38 cm` · `30 x 12 x 32 cm` · `30 x 12 x 41 cm` |
| `bolsas[i][logo]` | `Sin logo` · `Con logo` |
| `bolsas[i][cantidad]` | entero ≥ 1, obligatorio en cada línea |
| `mensaje` | comentarios, hasta 1.000 caracteres |
| `novedades` | `Sí` (solo llega si dejó marcada la casilla) |
| `web` | honeypot |
| `t` | ms que tardó en completar el form (< 3000 = robot) |

- `i` va de 0 a 9, una por cada tipo de bolsa del pedido.
- Ya no existen `Kraft`, `Blanco` ni `Mixto`. Esto afecta al dominio y a `/api/medidas`.
- **El mínimo de 1.000 unidades es sobre el total del pedido**, no por línea. El front muestra un aviso y no bloquea el envío.
- Respuesta: con `Accept: application/json`, `{"ok": true}` o `{"ok": false}`. Sin JavaScript, redirect 303 a `/index.html?enviado=1#cotizar` o `?error=1#cotizar`, como ya está implementado.
- Cuando esté la ruta, se cambia el `action` del `<form id="mp-form">` de `enviar.php` a `/api/cotizaciones`. Es una línea; la puede cambiar quien publique.
- **Correo (decisión del cliente: todo se maneja desde contacto@madypack.com.ar):**
  - `MAIL_HABILITADO=true` en producción.
  - `MAIL_DESTINO=contacto@madypack.com.ar`: ahí llegan las cotizaciones.
  - `MAIL_RESPUESTAS=contacto@madypack.com.ar`: si un cliente responde la confirmación, la respuesta tiene que llegar a contacto@, no a cotizacion@.
  - `MAIL_REMITENTE` y el usuario SMTP pueden seguir siendo `cotizacion@madypack.com.ar`, solo para enviar. Nadie revisa esa casilla, así que ninguna respuesta debe quedar ahí.
  - Probar con `./run.sh probar-correo` antes de migrar, y responder la confirmación de prueba para verificar que la respuesta llegue a contacto@.
- `frontend/enviar.php` ya procesa este formato y sirve de referencia para los mails. La confirmación al cliente **no incluye los comentarios**, a propósito, para que nadie use el form para mandar mensajes a terceros. Si el servidor de producción tiene PHP, también puede quedar como respaldo mientras tanto.

### 3. Indexación en producción

- En `madypack.com.ar` hay que sacar el `X-Robots-Tag: noindex, nofollow` del `.htaccess` y el `Disallow: /` del `robots.txt`.
- En `politica-de-privacidad.html` hay que cambiar `<meta name="robots" content="noindex, nofollow">` por `index, follow`.
- `robots.txt` de producción:

```
User-agent: *
Allow: /
Sitemap: https://madypack.com.ar/sitemap.xml
```

### 4. Pasos de la migración

1. Hacer un **respaldo completo del WordPress actual** (archivos y base de datos) antes de tocar nada.
2. Publicar `frontend/` y el backend en producción. Hacer un envío de prueba del formulario y revisar que lleguen los dos mails: a MadyPack y la confirmación al cliente.
3. Apuntar `madypack.com.ar` y `www.madypack.com.ar` al servidor nuevo, con HTTPS activo (en el `.htaccess` está la redirección a https).
4. Aplicar el punto 3 (indexación) y avisar a El Maizal para revisar el sitio publicado.
5. Dar de baja el WordPress, o al menos dejarlo fuera de línea. Sigue siendo un riesgo de seguridad si queda accesible.

---

## B. Opcional, después de migrar

### 5. Reseñas de Google (`GET /api/resenas`)

Las tarjetas ya están maquetadas. Mientras no exista la ruta, el front muestra un botón a la ficha de Google, así que **no bloquea la migración**. La ruta se configura en el atributo `data-endpoint` del `<div class="mp-reviews">`.

```json
{
  "promedio": 4.8,
  "total": 37,
  "url": "https://maps.google.com/?cid=...",
  "resenas": [
    { "autor": "María G.", "estrellas": 5, "texto": "…", "fecha": "hace 2 semanas" }
  ]
}
```

- `autor` y `texto` son obligatorios.
- El front muestra hasta 3 reseñas, en el orden en que llegan, y todo como texto plano.
- Sugerencia: API de Places (New) desde el servidor, con la clave solo ahí.

```
GET https://places.googleapis.com/v1/places/{PLACE_ID}?languageCode=es
X-Goog-FieldMask: rating,userRatingCount,googleMapsUri,reviews
```

| Places (New) | JSON |
|---|---|
| `rating` | `promedio` |
| `userRatingCount` | `total` |
| `googleMapsUri` | `url` |
| `reviews[].authorAttribution.displayName` | `autor` |
| `reviews[].rating` | `estrellas` |
| `reviews[].text.text` | `texto` |
| `reviews[].relativePublishTimeDescription` | `fecha` |

Conviene guardar la respuesta un tiempo y no consultar a Google en cada visita. Antes de definir cuánto, revisar las condiciones de Google Maps Platform.

### 6. API de Conversiones de Meta (CAPI)

El píxel y GA4 ya están en el front y se cargan solo con consentimiento. Los eventos son `Lead` (form enviado), `Contact` (clic a WhatsApp) y `ViewContent` (catálogo). Si se suma CAPI desde el servidor para el `Lead`, coordinar un `event_id` con el front para que Meta no lo cuente dos veces, y mandarlo solo si la persona aceptó las cookies.
