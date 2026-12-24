# Páginas internas

Una página interna (por ejemplo, la de bolsas personalizadas con logo o la de compras por mayor) se
agrega con un YAML. No hace falta tocar código.

## Cómo se agrega una página

1. Copiar `data/sitio/pages/ejemplo.yaml` como `data/sitio/pages/<slug>.yaml`. El nombre del archivo y el
   campo `slug` tienen que ser iguales, con minúsculas, números y guiones.
2. Poner los textos que aprobó ventas: `meta.title`, `meta.description`, `h1` y `parrafos`.
3. Opcional:
   - `preseleccion`: papel, manija y logo que el formulario deja elegidos. Tienen que existir en `data/catalogo.yaml`.
   - `preguntas`: si hay, se muestra la sección de preguntas y se genera su `FAQPage`.
   - `en_portada`: texto del enlace desde la portada. Sin este campo, la portada no enlaza a la página.
4. Dejar `publicada: false` mientras se revisa. Pasar a `publicada: true` cuando ventas lo apruebe.
5. Regenerar: `PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.generar_sitio`. Verificar con `--verificar`.

Cada YAML se valida aunque no esté publicado: un error de forma aparece antes de publicar.

## Qué sale al publicar

- `public/<slug>.html`, con su canónica (`https://madypack.com.ar/<slug>.html`), Open Graph, migas
  (`BreadcrumbList`) y `Service`. Si hay preguntas, también `FAQPage`.
- Entrada en `sitemap.xml`, al desplegar con INDEXABLE=true. La indexación la toma de la marca
  `<meta name="tipo-pagina" content="interna">` del HTML generado.
- Si `en_portada` está puesto, un enlace en la portada.
- El formulario de la página deja `page_location` en el evento `pedido` (el mismo `generate_lead`).

Si una página deja de estar publicada, el generador borra su archivo de `public/`. Solo toca archivos de
páginas declaradas en `data/sitio/pages/`.

## Caché de Cloudflare: una regla por cada ruta nueva

La regla de caché de Cloudflare lista las rutas del sitio. **Cada página interna publicada es una ruta
nueva y hay que sumarla a esa regla**, si no el sitio puede servirla con una caché vieja. Esa regla está
en el panel de Cloudflare: la cambia el dueño o DevOps, no este repo. Antes de publicar una página, agregar
su ruta (`/<slug>.html`) a la regla y verificarla con `curl -4`.

## Qué no cambia

- La portada se genera igual si no hay páginas publicadas o si ninguna pide `en_portada`.
- Los textos públicos los pone ventas. Los YAML de ejemplo no están publicados.
