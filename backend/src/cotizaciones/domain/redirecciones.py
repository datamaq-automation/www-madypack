"""Mapa de las URL de WordPress que el sitio nuevo no sirve tal cual.

Fuente de verdad del mapa. Las reglas de Apache (frontend/.htaccess) se derivan de acá:
hasta que se publiquen, estas rutas no redirigen.

- REDIRECCIONES_301: la URL tiene equivalente en el sitio nuevo.
- RUTAS_410: no existen ni existirán en el sitio nuevo.
- PENDIENTES: el destino depende de contenido que falta; no se inventa el texto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Redireccion:
    origen: str
    destino: str
    codigo: int = 301


_PRODUCTOS_CATALOGO: Final[tuple[str, ...]] = (
    "/productos/bolsa-de-papel-16x10x24/",
    "/productos/bolsa-de-papel-12x08x19-marron-100gr/",
    "/productos/bolsa-de-papel-26x12x36-marron-100gr/",
    "/productos/bolsa-de-papel-30x12x41-marron-100gr/",
    "/productos/bolsa-de-papel-12x08x19-blancas-100gr/",
    "/productos/bolsa-de-papel-22x10x30-blancas-80-gr/",
    "/productos/bolsa-de-papel-28-x-12-x-41-marron-80gr/",
    "/productos/bolsa-de-papel-22x10x30-marron100gr/",
    "/productos/1833/",
    "/product-category/bolsas-papel/",
)

REDIRECCIONES_301: Final[tuple[Redireccion, ...]] = (
    Redireccion("/quienes-somos/", "/"),
    Redireccion("/site/quienes-somos/", "/"),
    Redireccion("/cotizacion/", "/#cotizar"),
    Redireccion("/politica-de-privacidad/", "/politica-de-privacidad.html"),
    Redireccion("/productos/", "/#catalogo"),
    Redireccion("/productos/servicio-de-confeccion-de-bolsas-de-papel/", "/#cotizar"),
    *(Redireccion(origen, "/#catalogo") for origen in _PRODUCTOS_CATALOGO),
)

RUTAS_410: Final[tuple[str, ...]] = (
    "/checkout/",
    "/mi-cuenta/",
    "/agradecimiento/",
    "/gracias/",
)

# Sin destino todavía: falta el contenido. Se marcan y no se redirigen ni se dan por 410.
PENDIENTES: Final[tuple[str, ...]] = (
    "/terminos-y-condiciones/",
    "/contacto/",
)
