"""Reglas de indexación: contenido de robots.txt y sitemap.xml, y las marcas de noindex.

Sin E/S: el generador que escribe los archivos está en infrastructure/indexacion.py.
"""

from typing import Final

BASE_PUBLICA: Final = "https://madypack.com.ar"

# Rutas públicas que existen hoy en el frontend. Cada página nueva se agrega acá.
RUTAS_PUBLICAS: Final[tuple[str, ...]] = ("/", "/politica-de-privacidad.html")

# Bots de entrenamiento de IA: bloqueados en producción (política del dueño).
BOTS_ENTRENAMIENTO: Final[tuple[str, ...]] = (
    "Amazonbot",
    "Applebot-Extended",
    "Bytespider",
    "CCBot",
    "ClaudeBot",
    "Diffbot",
    "Google-Extended",
    "GPTBot",
    "omgili",
    "anthropic-ai",
    "Claude-Web",
    "cohere-ai",
    "MistralAI-Training",
    "meta-externalagent",
)

# Marcas que el HTML y el .htaccess llevan en el repo. El generador las reemplaza.
MARCA_META_ROBOTS: Final = "<!--INDEXABLE:meta-robots-->"
MARCA_X_ROBOTS: Final = "# INDEXABLE:x-robots-tag"
META_NOINDEX: Final = '<meta name="robots" content="noindex, nofollow">'
HEADER_NOINDEX: Final = 'Header always set X-Robots-Tag "noindex, nofollow"'


def robots_txt(indexable: bool) -> str:
    if not indexable:
        return "User-agent: *\nDisallow: /\n"
    bloqueos = "".join(f"User-agent: {bot}\nDisallow: /\n\n" for bot in BOTS_ENTRENAMIENTO)
    return f"User-agent: *\nAllow: /\n\n{bloqueos}Sitemap: {BASE_PUBLICA}/sitemap.xml\n"


def sitemap_xml() -> str:
    entradas = "".join(
        f"  <url>\n    <loc>{BASE_PUBLICA}{ruta}</loc>\n  </url>\n" for ruta in RUTAS_PUBLICAS
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entradas}"
        "</urlset>\n"
    )
