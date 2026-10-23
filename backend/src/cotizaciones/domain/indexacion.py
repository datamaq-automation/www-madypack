"""Reglas de indexación: contenido de robots.txt y sitemap.xml, y las marcas de noindex.

Sin E/S: el generador que escribe los archivos está en infrastructure/indexacion.py.
"""

from typing import Final

BASE_PUBLICA: Final = "https://madypack.com.ar"

# Rutas públicas que existen hoy en el frontend. Cada página nueva se agrega acá.
RUTAS_PUBLICAS: Final[tuple[str, ...]] = ("/", "/politica-de-privacidad.html")

# Bots que se permiten explícitamente con INDEXABLE=true: búsqueda, respuesta de IA y entrenamiento
# (decisión del dueño, 22/10). Los de Google y Bing ya entran por "User-agent: *".
BOTS_PERMITIDOS: Final[tuple[str, ...]] = (
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "Claude-SearchBot",
    "ClaudeBot",
    "GPTBot",
    "Google-Extended",
    "Applebot-Extended",
    "Googlebot",
    "Bingbot",
)

# Bots que se bloquean con INDEXABLE=true. Los buscadores comerciales (Baiduspider, SemrushBot-SWA,
# AwarioSmartBot, AwarioRssBot, GoogleOther) quedan fuera: entran por "User-agent: *".
BOTS_BLOQUEADOS: Final[tuple[str, ...]] = (
    "CCBot",
    "Bytespider",
    "Amazonbot",
    "Diffbot",
    "meta-externalagent",
    "anthropic-ai",
    "cohere-ai",
    "MistralAI-Training",
    "omgili",
    "Claude-Web",
    "magpie-crawler",
    "KimiBot",
    "CitibotSiteCrawler",
    "Google-CloudVertexBot",
    "QualifiedBot",
    "Cotoyogi",
    "ICC-Crawler",
    "atlassian-bot",
    "FishBot",
    "BorderxBot",
    "NavuBot",
    "WARDBot",
    "PetalBot",
)

# Marcas que el HTML y el .htaccess llevan en el repo. El generador las reemplaza.
MARCA_META_ROBOTS: Final = "<!--INDEXABLE:meta-robots-->"
MARCA_X_ROBOTS: Final = "# INDEXABLE:x-robots-tag"
META_NOINDEX: Final = '<meta name="robots" content="noindex, nofollow">'
HEADER_NOINDEX: Final = 'Header always set X-Robots-Tag "noindex, nofollow"'


def robots_txt(indexable: bool) -> str:
    if not indexable:
        return "User-agent: *\nDisallow: /\n"
    permitidos = "".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in BOTS_PERMITIDOS)
    bloqueados = "".join(f"User-agent: {bot}\nDisallow: /\n\n" for bot in BOTS_BLOQUEADOS)
    return (
        f"User-agent: *\nAllow: /\n\n{permitidos}{bloqueados}Sitemap: {BASE_PUBLICA}/sitemap.xml\n"
    )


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
