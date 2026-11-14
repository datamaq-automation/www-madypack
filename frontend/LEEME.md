# MadyPack · Onepage — cómo subirla y ponerla en marcha

## Qué hay en esta carpeta

| Archivo / carpeta | Para qué sirve |
|---|---|
| `index.html` | La estructura y el contenido de la página (y el JavaScript). |
| `assets/css/estilos.css` | Todos los estilos de la página: colores, tipografía, tamaños y versión mobile/tablet. |
| `assets/css/legales.css` | Estilos de la página de política de privacidad. |
| `enviar.php` | Recibe el formulario, manda el mail a MadyPack y guarda cada pedido. |
| `assets/` | Imágenes (WebP), íconos y logos (SVG optimizados), tipografía Inter. |
| `datos/` | Acá se va armando `cotizaciones.csv`, la base de clientes. Está bloqueada al público. |
| `.htaccess` | Compresión, caché, seguridad y bloqueo de `datos/` (hostings con Apache). |
| `robots.txt`, `sitemap.xml` | Para buscadores. |
| `favicon.ico`, `favicon-32.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest` | Íconos de la pestaña, del celular y de los resultados de Google. |
| `assets/catalogo-madypack.pdf` | El catálogo que se descarga desde el botón de la sección Catálogo. |
| `assets/img/og-madypack.jpg` | La imagen que aparece al compartir el link en WhatsApp, redes, etc. |

## Cómo editar los estilos

Los estilos están en `assets/css/estilos.css`, separados del HTML. Los colores están al principio, como variables con los mismos nombres que en Figma (por ejemplo `--color-brand-accent`): si se cambia un color ahí, cambia en toda la página.

Cada vez que se edite un CSS, cambiar el número que va después de `?v=` en el `<link rel="stylesheet">` del HTML (por ejemplo `?v=20261028` → `?v=20261105`). Así los navegadores que ya visitaron el sitio descargan la versión nueva en lugar de usar la guardada.

## 1. Antes de subir

1. **Dominio.** Todo está armado para `https://madypack.com.ar/`. Si el dominio es otro, buscar y reemplazar `madypack.com.ar` en `index.html`, `robots.txt` y `sitemap.xml` (salvo la dirección de mail).
2. **Mail.** Abrir `enviar.php` y revisar el bloque de configuración del principio:
   - `MAIL_DESTINO`: a dónde llegan las cotizaciones.
   - `MAIL_REMITENTE`: tiene que ser una casilla **del mismo dominio** del sitio (por ejemplo `web@madypack.com.ar`). Si se usa una de Gmail, los mails suelen caer en spam o no llegar.
   - `MAIL_RESPUESTAS`: si el cliente responde el mail de confirmación, le llega a esta casilla.
   - `MAIL_CONFIRMACION`: `true` para mandarle al cliente un mail de confirmación con el resumen de su pedido.
   - `GUARDAR_CSV`: `true` para armar la base de clientes.
   - `MAX_ENVIOS_HORA`: cuántos envíos por hora se aceptan desde una misma conexión (antispam).
3. **Opciones del pedido.** El formulario tiene una línea por cada tipo de bolsa (papel, manija, medida, logo y cantidad) y el botón "+ Agregar otro tipo de bolsa" (hasta 10 líneas). Las opciones están en la primera línea del bloque "Tu pedido" en `index.html`. **Si se agrega o cambia una opción (por ejemplo una medida nueva), hay que sumarla también en `enviar.php`, en la lista `OPCIONES`**; si no, esa opción llega como "sin especificar".
4. **Catálogo descargable.** El botón "Descargar catálogo" de la sección Catálogo descarga `assets/catalogo-madypack.pdf`. Para actualizar el catálogo, reemplazar ese archivo por el nuevo **con el mismo nombre exacto** (todo en minúsculas, sin tildes ni espacios). Conviene que pese menos de 3 MB: se puede comprimir en ilovepdf.com o desde Acrobat ("Reducir tamaño"). Si el peso cambia mucho, actualizar también el texto "(PDF, 1,4 MB)" del botón en `index.html`.

## 2. Subir al hosting

Subir **todo el contenido** de esta carpeta (incluidos los archivos que empiezan con punto, como `.htaccess`) a la raíz pública del hosting, normalmente `public_html/`. Con el administrador de archivos de cPanel o por FTP (FileZilla). En FileZilla: menú *Servidor → Forzar mostrar archivos ocultos* para ver el `.htaccess`.

Cuando el certificado SSL (https) esté activo, abrir `.htaccess` y descomentar las 3 líneas de "Forzar HTTPS".

## 3. Probar el formulario

1. Completar el formulario en el sitio publicado y tocar **Enviar para cotizar**.
2. Tiene que aparecer el mensaje "¡Gracias por contactarte!" en el lugar del formulario, con los botones **Consultar por WhatsApp** y **Solicitar otra cotización**.
3. Revisar que el mail haya llegado a `MAIL_DESTINO` (y mirar en spam la primera vez).
4. Revisar que la casilla que se usó en el formulario haya recibido la confirmación "Recibimos tu solicitud de cotización · MadyPack".

Si aparece el aviso rojo "No pudimos enviar tu solicitud", el hosting no está mandando mails con PHP. Opciones, de la más simple a la más robusta:
- Pedir al soporte del hosting que habilite la función `mail()` de PHP y crear la casilla de `MAIL_REMITENTE`.
- Pasar a envío por SMTP (con usuario y contraseña de una casilla real). Requiere sumar la librería PHPMailer.

**Requisito:** hosting con PHP 7.4 o superior. Casi todos los planes compartidos lo tienen. Si el hosting es solo de archivos estáticos (sin PHP), el formulario no puede mandar mails por sí mismo y hay que usar un servicio externo de formularios.

**Verificación anti-robots:** arriba del botón de envío aparece la casilla de Cloudflare Turnstile ("Verificá que sos un ser humano"). Sin tildarla no se puede enviar. Solo aparece si en el servidor está cargada la clave pública (`MADY_TURNSTILE_SITEKEY`); el backend valida cada envío con la clave secreta.

## 4. Base de datos de clientes

Cada envío se suma como una fila en `datos/cotizaciones.csv` (fecha, nombre, empresa, email, celular, pedido, total de unidades, comentarios, si acepta promociones, y si salieron bien el mail a MadyPack y la confirmación al cliente). En la columna "Pedido" cada tipo de bolsa va en un renglón, por ejemplo: `1) Kraft marrón · Sin manija · 12 x 8 x 19 cm · Sin logo · 50 u.`

Si la planilla ya existía con las columnas del formulario anterior, `enviar.php` la guarda sola como `cotizaciones-anterior-FECHA.csv` y empieza una nueva con las columnas actuales. No se pierde nada. Se descarga desde el administrador de archivos del hosting y se abre con Excel o Google Sheets.

La carpeta está bloqueada para que nadie pueda abrirla desde el navegador. Para verificarlo, entrar a `https://madypack.com.ar/datos/cotizaciones.csv`: tiene que dar error 403 (prohibido).

### Uso para promociones: cómo quedar resguardados (Ley 25.326)

La ley permite usar para publicidad los datos que la propia persona entregó, siempre que sepa para qué se usan y pueda darse de baja gratis y en cualquier momento. Con eso en mente, el sitio ya hace su parte:

- La casilla "Quiero recibir novedades y promociones" viene **marcada**, pero la persona puede desmarcarla antes de enviar.
- Debajo hay un aviso de para qué se usan los datos y cómo pedir la baja, con link a la política de privacidad.
- El mail de confirmación le repite al cliente si aceptó o no las promociones y cómo darse de baja.
- La planilla guarda la fecha y el "Sí/No" de cada persona: es la constancia de su consentimiento.

**Lo que tiene que hacer MadyPack (5 reglas simples):**

1. **Mandar promociones solo a quienes tengan "Sí"** en la columna "Acepta promociones". Al pasar la base a Mailchimp, Brevo o la herramienta que usen, filtrar por esa columna.
2. **Que cada mail promocional tenga un link o aviso para darse de baja.** Las herramientas de mailing lo agregan solas. Si mandan desde Gmail, sumar al pie: *"Si no querés recibir más novedades, respondé este mail con la palabra BAJA."*
3. **Atender rápido los pedidos de baja o de borrado**, sin pedir explicaciones ni cobrar nada: cambiar la fila a "No" (o borrarla) en la planilla y en la herramienta de mailing. Plazos de la ley: hasta 10 días corridos para mostrarle a alguien qué datos tienen de él, y hasta 5 días hábiles para corregirlos o borrarlos.
4. **No compartir ni vender la base** a nadie.
5. **No borrar las fechas** de la planilla y descargarla de vez en cuando como respaldo.

La política de privacidad ya tiene la razón social (Cooperativa de Trabajo Madygraf Ltda.) y el CUIT (33-71465177-9).

**Registro en la AAIP (opcional):** la inscripción obligatoria en el Registro Nacional de Bases de Datos alcanza a las bases privadas "destinadas a dar informes", y esta base es de uso interno. Igual, si quieren quedar más cubiertos, el trámite es gratuito y online: se hace por Trámites a Distancia (TAD) con Clave Fiscal nivel 2 y una copia del estatuto de la cooperativa.

### Mail de confirmación al cliente

Tiene un texto fijo de MadyPack y el resumen del pedido (una fila por cada tipo de bolsa con el total, y los datos de contacto), más un botón a WhatsApp. **No incluye el campo "Comentarios"**: como es texto libre, alguien podría usarlo para mandarle mensajes a terceros desde la casilla de MadyPack. Los comentarios solo llegan a MadyPack.

## 5. Reseñas de Google

Las tarjetas de reseñas ya están maquetadas con el diseño de Figma. Los datos los entrega el backend en `/api/resenas` (ruta configurable en el atributo `data-endpoint` del `<div class="mp-reviews">`). El formato está en `PARA-EL-BACKEND.md`.

Mientras el backend no las entregue, la sección muestra solo el botón **"Ver reseñas en Google"**, que lleva a la ficha de MadyPack. La página funciona igual.

## 6. Medición para campañas (Google Analytics y píxel de Meta)

Ya está instalada y apagada. Para activarla:

1. En `index.html`, buscar `MP_MEDICION` (está al principio, en el `<head>`).
2. Pegar el ID de Google Analytics 4 en `ga4` (empieza con `G-`) y el ID del píxel de Meta en `metaPixel` (solo números).
3. Subir `index.html`.

Cómo funciona:
- **Mientras los IDs estén vacíos no se carga nada** y no aparece el aviso de cookies.
- Con los IDs cargados, al entrar aparece el aviso de cookies. **Google y Meta solo se cargan si la persona toca "Aceptar"**. Si rechaza, el sitio funciona igual. Al pie hay un botón "Configurar cookies" para cambiar la decisión.
- Solo mide en `madypack.com.ar` (lista `dominios`), para no mezclar las visitas de prueba. Para probar en testing, abrir la página con `?probar-medicion=1` al final de la dirección.

Conversiones que se registran (sin nombre, e-mail ni teléfono):

| Qué pasa | Google Analytics | Meta |
|---|---|---|
| Se envía el formulario con éxito | `generate_lead` (con cantidad de tipos de bolsa y unidades) | `Lead` |
| Clic en cualquier botón de WhatsApp | `click_whatsapp` (con la ubicación del botón) | `Contact` |
| Clic en "Descargar catálogo" | `file_download` | `ViewContent` |

En Meta, la campaña de "clientes potenciales" se optimiza con `Lead`. En Google Analytics, marcar `generate_lead` y `click_whatsapp` como eventos clave (Administrar → Eventos clave).

La política de privacidad ya explica estas cookies.

## 7. Mapa

Es la inserción estándar de Google Maps y no necesita clave. Para que muestre exactamente la ficha del negocio: Google Maps → abrir la ficha → **Compartir → Insertar un mapa** → copiar el `src` del `<iframe>` y reemplazarlo en `index.html` (sección Contacto).

## 8. Después de publicar

- Dar de alta el sitio en **Google Search Console** y enviar `https://madypack.com.ar/sitemap.xml`.
- Probar cómo se ve el link al compartirlo: pegarlo en un chat de WhatsApp.
- Probar el switch de modo oscuro y el menú en el celular.

## Qué se cuidó

**SEO:** título y descripción, URL canónica, datos estructurados de negocio local (dirección, teléfono, mail, productos), imagen para redes, `sitemap.xml`, `robots.txt`, un único `h1` y jerarquía de títulos ordenada, textos alternativos en todas las imágenes.

**Accesibilidad (WCAG 2.2 AA):** enlace "Saltar al contenido", navegación completa con teclado y foco visible, contraste verificado en modo claro y oscuro, etiquetas en todos los campos, errores del formulario anunciados y asociados a cada campo, mensaje de confirmación que recibe el foco, botones de al menos 24 px, respeto de la preferencia de "reducir movimiento". Auditado con axe-core sin errores en desktop, tablet y mobile.

**Rendimiento:** imágenes en WebP con versiones por tamaño de pantalla (pasaron de casi 18 MB en PNG a unos 300 KB), SVG optimizados, tipografía alojada en el propio sitio, carga diferida de imágenes y mapa.
