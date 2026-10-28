# MadyPack · Qué necesita el front del backend

Notas del front para quien hace el backend. Archivos de referencia: `index.html` (el JS está al final) y `assets/css/estilos.css`.

---

## 1. Reseñas de Google

El front ya tiene armadas las tarjetas de reseñas con el diseño de Figma. Solo necesita que el backend entregue los datos.

### Qué pide el front

```
GET /api/resenas
Accept: application/json
```

La ruta se configura en `index.html`, en el atributo `data-endpoint` del `<div class="mp-reviews">`. Si el backend la sirve en otra URL, se cambia ahí. Tiene que ser del mismo dominio o tener CORS habilitado.

### Qué tiene que responder

```json
{
  "promedio": 4.8,
  "total": 37,
  "url": "https://maps.google.com/?cid=...",
  "resenas": [
    {
      "autor": "María G.",
      "estrellas": 5,
      "texto": "Pedimos 2.000 bolsas con nuestro logo...",
      "fecha": "hace 2 semanas"
    }
  ]
}
```

| Campo | Obligatorio | Qué hace el front |
|---|---|---|
| `resenas[].autor` | sí | Nombre debajo de la línea. |
| `resenas[].texto` | sí | Texto de la reseña. Las reseñas sin `autor` o sin `texto` se descartan. |
| `resenas[].estrellas` | no | De 0 a 5; se redondea. |
| `resenas[].fecha` | no | Se muestra como "HACE 2 SEMANAS · GOOGLE". Va tal cual llega, así que conviene mandarla ya en texto legible. |
| `promedio` + `total` | no | Si vienen los dos, arriba se muestra "4,8 de 5 estrellas · 37 reseñas en Google". |
| `url` | no | Link del botón "Ver todas las reseñas en Google". Tiene que empezar con `https://`. Si no viene, se usa el link de la ficha que ya está en el HTML. |

- El front muestra **como máximo 3 reseñas**, en el orden en que llegan. La elección y el orden de las reseñas los decide el backend.
- Todo se muestra como **texto plano**: si llega HTML, se ve tal cual y no se interpreta.
- Si la ruta falla, tarda, devuelve un error o no trae reseñas, la sección muestra solo el botón "Ver reseñas en Google". La página no se rompe.

### Cómo obtenerlas de Google (sugerencia)

Con la **API de Places (New)**, desde el servidor:

```
GET https://places.googleapis.com/v1/places/{PLACE_ID}?languageCode=es
X-Goog-Api-Key: <clave>
X-Goog-FieldMask: rating,userRatingCount,googleMapsUri,reviews
```

Correspondencia con el JSON del front:

| Places (New) | JSON del front |
|---|---|
| `rating` | `promedio` |
| `userRatingCount` | `total` |
| `googleMapsUri` | `url` |
| `reviews[].authorAttribution.displayName` | `autor` |
| `reviews[].rating` | `estrellas` |
| `reviews[].text.text` (o `originalText.text`) | `texto` |
| `reviews[].relativePublishTimeDescription` | `fecha` |

- La clave queda **solo en el servidor**, restringida a la API de Places. Nunca va en el HTML.
- Google devuelve como máximo 5 reseñas por ficha.
- Conviene guardar la respuesta un tiempo y no llamar a Google en cada visita, por costo y velocidad. Antes de definir cuánto tiempo, revisar las condiciones de Google Maps Platform sobre almacenamiento de datos de Places.
- Google pide mostrar la atribución. El front ya muestra "Google" en cada tarjeta, el resumen "reseñas en Google" y el link a la ficha. Si los términos vigentes piden algo más (por ejemplo, el logo), avisar y se suma.

---

## 2. Formulario de cotización: qué manda el front

Ahora el pedido admite **varios tipos de bolsa**: una línea por tipo, hasta 10. El front hace un `POST` como `multipart/form-data` a la URL del atributo `action` del `<form id="mp-form">`, que hoy es `enviar.php` y se cambia por la ruta del backend.

| Campo | Tipo | Notas |
|---|---|---|
| `nombre` | texto | Obligatorio |
| `empresa` | texto | |
| `email` | email | Obligatorio |
| `celular` | texto | Opcional; si viene, al menos 8 dígitos |
| `bolsas[0][papel]` | `Kraft marrón` / `Kraft blanco` | |
| `bolsas[0][manija]` | `Con manija` / `Sin manija` | |
| `bolsas[0][medida]` | `12 x 8 x 19 cm`, `12 x 8 x 26 cm`, `12 x 8 x 41 cm`, `16 x 10 x 24 cm`, `22 x 10 x 30 cm`, `22 x 10 x 41 cm`, `26 x 12 x 36 cm`, `28 x 16 x 38 cm`, `30 x 12 x 32 cm`, `30 x 12 x 41 cm` | |
| `bolsas[0][logo]` | `Sin logo` / `Con logo` | |
| `bolsas[0][cantidad]` | número entero ≥ 1 | Obligatorio en cada línea |
| `bolsas[1][...]` … `bolsas[9][...]` | | Una por cada línea extra |
| `mensaje` | texto | Comentarios, hasta 1.000 caracteres |
| `novedades` | `Sí` | Solo llega si dejó marcada la casilla de promociones |
| `web` | texto | Trampa antispam (honeypot): si viene con algo, es un robot |
| `t` | número | Milisegundos que tardó en completar el form; si es menor a 3000, es un robot |

- El pedido mínimo es de 1.000 unidades **en total**. El front solo muestra un aviso y no bloquea el envío.
- Respuesta que espera el front: si pide `Accept: application/json`, un JSON `{"ok": true}` o `{"ok": false}`. Con `ok: true` muestra el mensaje de "¡Gracias por contactarte!"; si no, el aviso de error.
- Sin JavaScript, el form se envía normal. En ese caso el front espera una redirección a `index.html?enviado=1#cotizar` si salió bien, o a `?error=1` si falló.
- En `enviar.php` está la implementación actual de referencia: validaciones, armado de los dos mails, CSV. La confirmación al cliente **no incluye los comentarios** a propósito, para que nadie pueda usar el formulario para mandarle mensajes a terceros desde la casilla de MadyPack.
