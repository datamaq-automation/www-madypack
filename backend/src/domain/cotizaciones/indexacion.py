# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reglas de indexación: contenido de robots.txt y sitemap.xml, y las marcas de noindex.

Sin E/S: el generador que escribe los archivos está en infrastructure/indexacion.py.
"""

import re
from collections.abc import Mapping
from typing import Final

BASE_PUBLICA: Final = "https://madypack.com.ar"

# Rutas públicas que existen hoy en el frontend. Cada página nueva se agrega acá.
RUTAS_PUBLICAS: Final[tuple[str, ...]] = (
    "/",
    "/politica-de-privacidad.html",
)

# Política A (decidida por el dueño el 07/11/2026): con INDEXABLE=true se permiten los bots de
# búsqueda y de respuesta de IA, y se bloquean los de entrenamiento. Google y Bing también entran
# por "User-agent: *". Fuentes oficiales: developers.openai.com/api/docs/bots,
# support.claude.com/en/articles/8896518, docs.perplexity.ai/docs/resources/perplexity-crawlers,
# developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers,
# support.apple.com/en-us/119829, developer.amazon.com/amazonbot, commoncrawl.org/ccbot.
BOTS_PERMITIDOS: Final[tuple[str, ...]] = (
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "Perplexity-User",
    "Claude-SearchBot",
    "Claude-User",
    "Amzn-SearchBot",
    "meta-externalagent",
    "Amazonbot",
    "Applebot",
    "Googlebot",
    "Bingbot",
)

# Bots que se bloquean con INDEXABLE=true: entrenamiento de modelos, y el rastreador de Common Crawl
# (sus datos alimentan entrenamiento). Los buscadores comerciales (Baiduspider, SemrushBot-SWA,
# AwarioSmartBot, AwarioRssBot, GoogleOther) quedan fuera: entran por "User-agent: *".
BOTS_BLOQUEADOS: Final[tuple[str, ...]] = (
    "GPTBot",
    "ClaudeBot",
    "MistralAI-Training",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
    "Bytespider",
    "Diffbot",
    "magpie-crawler",
    "KimiBot",
    "Google-CloudVertexBot",
    "ICC-Crawler",
)

# El frontend se publica como lo entrega El Maizal, sin marcas: el generador ajusta estas líneas.
META_NOINDEX: Final = '<meta name="robots" content="noindex, nofollow">'
META_INDEX: Final = '<meta name="robots" content="index, follow">'
HEADER_NOINDEX: Final = 'Header always set X-Robots-Tag "noindex, nofollow"'


def robots_txt(indexable: bool) -> str:
    if not indexable:
        return "User-agent: *\nDisallow: /\n"
    permitidos = "".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in BOTS_PERMITIDOS)
    bloqueados = "".join(f"User-agent: {bot}\nDisallow: /\n\n" for bot in BOTS_BLOQUEADOS)
    return (
        f"User-agent: *\nAllow: /\n\n{permitidos}{bloqueados}Sitemap: {BASE_PUBLICA}/sitemap.xml\n"
    )


_FECHA: Final = re.compile(r"\d{4}-\d{2}-\d{2}")


def archivo_de_ruta(ruta: str) -> str:
    """Archivo del frontend que sirve una ruta pública: "/" es index.html."""
    return "index.html" if ruta == "/" else ruta.lstrip("/")


def sitemap_xml(fechas: Mapping[str, str] | None = None) -> str:
    """`fechas`: ruta pública -> AAAA-MM-DD del último cambio real. Sin fecha, no hay lastmod."""
    fechas = fechas or {}
    for ruta, fecha in fechas.items():
        if not _FECHA.fullmatch(fecha):
            raise ValueError(f"fecha inválida para {ruta}: {fecha!r}")
    entradas = "".join(
        f"  <url>\n    <loc>{BASE_PUBLICA}{ruta}</loc>\n"
        + (f"    <lastmod>{fechas[ruta]}</lastmod>\n" if ruta in fechas else "")
        + "  </url>\n"
        for ruta in RUTAS_PUBLICAS
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entradas}"
        "</urlset>\n"
    )


def llms_txt() -> str:
    """Resumen para modelos de lenguaje (llms.txt). Solo hechos que ya están en la portada: sin
    precios ni promesas nuevas. El contacto se remite a la portada para no repetir (y desalinear)
    datos que viven allí. Si cambia la portada, se revisa este texto (lo cubre un test)."""
    return (
        "# MadyPack\n\n"
        "> Fábrica cooperativa de bolsas de papel en Garín, Buenos Aires. Fabricamos bolsas de "
        "papel kraft marrón y kraft blanco, con y sin manija, y personalizadas con el logo del "
        "cliente. Es una marca de la Cooperativa de Trabajo Madygraf Ltda.\n\n"
        "## Qué ofrecemos\n\n"
        "- Bolsa de papel kraft blanco con manija\n"
        "- Bolsa de papel kraft marrón con manija\n"
        "- Bolsa de papel kraft blanco sin manija\n"
        "- Bolsa de papel kraft marrón sin manija\n"
        "- Bolsa de papel personalizada con logo\n\n"
        "## Condiciones\n\n"
        "- Pedido mínimo: 1.000 unidades.\n"
        "- Envíos a todo el país. El envío es gratis a AMBA a partir de 5.000 unidades.\n"
        "- Se paga por transferencia o en efectivo. Facturamos A y B.\n"
        "- El precio depende del modelo, la cantidad y la personalización: se cotiza por "
        "formulario o por WhatsApp.\n\n"
        "## Enlaces\n\n"
        f"- [Portada, catálogo y preguntas frecuentes]({BASE_PUBLICA}/)\n"
        f"- [Pedir una cotización]({BASE_PUBLICA}/#cotizar)\n"
        f"- [Contacto y ubicación]({BASE_PUBLICA}/#contacto)\n"
        f"- [Política de privacidad]({BASE_PUBLICA}/politica-de-privacidad.html)\n"
    )
