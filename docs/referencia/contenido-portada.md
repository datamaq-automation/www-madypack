# Textos de <head> de la portada

- **Dónde se edita:** `data/sitio/home.yaml`. Título, descripción, canónica (`url`) y los textos de redes (`og_title`, `og_description`).
- **Mínimo de unidades:** en la descripción se escribe `{cantidad_minima}`. Sale de `data/catalogo.yaml`; no se escribe a mano.
- **Sección opcional para compras por mayor:** bloque `wholesale` con `title` y `paragraph`. Si no está, no se genera nada.
- **Cómo regenerar:** `PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.generar_sitio` (escribe `public/index.html` y `public/politica-de-privacidad.html`; no editar `public/` a mano).
- **Verificar:** el mismo comando con `--verificar` sale en 0 si `public/` está al día.

Las páginas internas (bolsas personalizadas, mayoristas y otras) se agregan con su propio YAML en `data/sitio/pages/`: ver `docs/referencia/paginas.md`.
