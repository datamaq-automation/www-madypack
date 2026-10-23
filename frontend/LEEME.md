# MadyPack · Onepage — cómo subirla y ponerla en marcha

## Qué hay en esta carpeta

| Archivo / carpeta | Para qué sirve |
|---|---|
| `index.html` | La página completa, con el CSS y el JavaScript adentro. |
| `enviar.php` | Recibe el formulario, manda el mail a MadyPack y guarda cada pedido. |
| `assets/` | Imágenes (WebP), íconos y logos (SVG optimizados), tipografía Inter. |
| `datos/` | Acá se va armando `cotizaciones.csv`, la base de clientes. Está bloqueada al público. |
| `.htaccess` | Compresión, caché, seguridad y bloqueo de `datos/` (hostings con Apache). |
| `robots.txt`, `sitemap.xml` | No están en el repo: los genera el despliegue según `INDEXABLE` (ver abajo). |
| `favicon.ico`, `favicon-32.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest` | Íconos de la pestaña, del celular y de los resultados de Google. |
| `assets/img/og-madypack.jpg` | La imagen que aparece al compartir el link en WhatsApp, redes, etc. |

## Indexación (`INDEXABLE`)

Staging y producción usan el mismo código. La diferencia es la variable `INDEXABLE` del entorno (default `false`):

- `false` (staging): `robots.txt` con `Disallow: /`, `noindex, nofollow` en las páginas y en la cabecera `X-Robots-Tag`.
- `true` (producción): `robots.txt` con `Allow: /` y el `Sitemap`, sin `noindex`.

El despliegue arma la carpeta publicada desde el repo y corre, una sola vez, sobre esa copia:

    python -m cotizaciones.infrastructure.indexacion <carpeta-publicada>

Reemplaza las marcas `<!--INDEXABLE:meta-robots-->` y `# INDEXABLE:x-robots-tag` y escribe `robots.txt` y `sitemap.xml`. Si una marca falta, falla: no genera dos veces sobre la misma copia.

**Corte a producción:** cambiar `INDEXABLE=true` en el entorno de producción, copiar el repo a una carpeta nueva, correr el comando de arriba sobre esa copia y publicarla. No se toca el vhost.

**Paso manual antes del corte:** revisar que los nombres de bots de `backend/src/cotizaciones/domain/indexacion.py` sigan vigentes en la documentación oficial de cada proveedor. El despliegue de staging no lo hace.

## 1. Antes de subir

1. **Dominio.** Todo está armado para `https://madypack.com.ar/`. Si el dominio es otro, buscar y reemplazar `madypack.com.ar` en `index.html` y en `backend/src/cotizaciones/domain/indexacion.py` (salvo la dirección de mail).
2. **Mail.** Abrir `enviar.php` y revisar el bloque de configuración del principio:
   - `MAIL_DESTINO`: a dónde llegan las cotizaciones.
   - `MAIL_REMITENTE`: tiene que ser una casilla **del mismo dominio** del sitio (por ejemplo `web@madypack.com.ar`). Si se usa una de Gmail, los mails suelen caer en spam o no llegar.
   - `MAIL_RESPUESTAS`: si el cliente responde el mail de confirmación, le llega a esta casilla.
   - `MAIL_CONFIRMACION`: `true` para mandarle al cliente un mail de confirmación con el resumen de su pedido.
   - `GUARDAR_CSV`: `true` para armar la base de clientes.
   - `MAX_ENVIOS_HORA`: cuántos envíos por hora se aceptan desde una misma conexión (antispam).
3. **Opciones de "Tamaño".** Ya están cargadas las 10 medidas (en cm, Ancho x Fuelle x Largo). Para sumar o quitar una, editar los `<option>` del campo "Tamaño" en `index.html`.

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

## 4. Base de datos de clientes

Cada envío se suma como una fila en `datos/cotizaciones.csv` (fecha, nombre, empresa, email, celular, cantidad, tamaño, manija, papel, logo, comentarios, si acepta promociones, y si salieron bien el mail a MadyPack y la confirmación al cliente). Se descarga desde el administrador de archivos del hosting y se abre con Excel o Google Sheets.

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

**Antes de publicar:** completar en `politica-de-privacidad.html` la razón social de la cooperativa y el CUIT (están entre corchetes).

**Registro en la AAIP (opcional):** la inscripción obligatoria en el Registro Nacional de Bases de Datos alcanza a las bases privadas "destinadas a dar informes", y esta base es de uso interno. Igual, si quieren quedar más cubiertos, el trámite es gratuito y online: se hace por Trámites a Distancia (TAD) con Clave Fiscal nivel 2 y una copia del estatuto de la cooperativa.

### Mail de confirmación al cliente

Tiene un texto fijo de MadyPack y el resumen del pedido (medidas, cantidad, papel, datos de contacto), más un botón a WhatsApp. **No incluye el campo "Comentarios"**: como es texto libre, alguien podría usarlo para mandarle mensajes a terceros desde la casilla de MadyPack. Los comentarios solo llegan a MadyPack.

## 5. Widget de reseñas de Google

El espacio está en `index.html`, dentro de `<div class="mp-reviews">`. Hay que borrar el `<div class="mp-reviews__placeholder">` y pegar en su lugar el código del widget.

**No hace falta ningún permiso ni validación sobre la cuenta de Google de MadyPack**: las reseñas de una ficha pública de Google Maps se pueden mostrar sin acceso a la cuenta. Hay dos caminos:

### Opción A · Servicio de widgets (recomendada)
Servicios como **Trustindex**, **Elfsight** o similares:
1. Crear una cuenta en el servicio.
2. Buscar la ficha del negocio por nombre o dirección y conectarla.
3. Elegir el diseño (tarjetas, carrusel) y ajustar los colores a los del sitio: azul `#1e3a7b`, celeste `#0b6bcb`, fondo de tarjeta `#eef1f6`.
4. Copiar el código que dan (suele ser un `<script>` y un `<div>`) y pegarlo en el lugar indicado.

No requiere programar ni crear claves. Antes de elegir, revisar qué incluye el plan gratuito: suele limitar la cantidad de reseñas, cada cuánto se actualizan o mostrar la marca del servicio.

### Opción B · API de Google Places (diseño 100 % propio)
Permite mostrar las reseñas con el diseño de las tarjetas de Figma, pero:
- Requiere una cuenta de **Google Cloud con facturación activa** (tarjeta cargada; hay un uso mensual gratuito).
- Hay que crear una **clave de API** y restringirla al dominio del sitio.
- Google devuelve **como máximo 5 reseñas** y elige cuáles.
- Hay que mostrar la atribución de Google junto a las reseñas.

Solo conviene si el diseño de los widgets no convence.

## 6. Mapa

Es la inserción estándar de Google Maps y no necesita clave. Para que muestre exactamente la ficha del negocio: Google Maps → abrir la ficha → **Compartir → Insertar un mapa** → copiar el `src` del `<iframe>` y reemplazarlo en `index.html` (sección Contacto).

## 7. Después de publicar

- Dar de alta el sitio en **Google Search Console** y enviar `https://madypack.com.ar/sitemap.xml`.
- Probar cómo se ve el link al compartirlo: pegarlo en un chat de WhatsApp.
- Probar el switch de modo oscuro y el menú en el celular.

## Qué se cuidó

**SEO:** título y descripción, URL canónica, datos estructurados de negocio local (dirección, teléfono, mail, productos), imagen para redes, `sitemap.xml`, `robots.txt`, un único `h1` y jerarquía de títulos ordenada, textos alternativos en todas las imágenes.

**Accesibilidad (WCAG 2.2 AA):** enlace "Saltar al contenido", navegación completa con teclado y foco visible, contraste verificado en modo claro y oscuro, etiquetas en todos los campos, errores del formulario anunciados y asociados a cada campo, mensaje de confirmación que recibe el foco, botones de al menos 24 px, respeto de la preferencia de "reducir movimiento". Auditado con axe-core sin errores en desktop, tablet y mobile.

**Rendimiento:** imágenes en WebP con versiones por tamaño de pantalla (pasaron de casi 18 MB en PNG a unos 300 KB), SVG optimizados, tipografía alojada en el propio sitio, carga diferida de imágenes y mapa.
