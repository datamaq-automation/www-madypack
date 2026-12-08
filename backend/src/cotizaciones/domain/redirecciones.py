# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mapa de las URL de WordPress que el sitio nuevo no sirve tal cual.

Fuente de verdad del mapa. Las reglas de Apache (frontend/.htaccess) se derivan de acá:
hasta que se publiquen, estas rutas no redirigen.

- REDIRECCIONES_301: la URL tiene equivalente en el sitio nuevo.
- RUTAS_410: no existen ni existirán en el sitio nuevo.
- PREFIJOS_410: familias de URL de WordPress (plugins, temas, API REST) que tampoco existirán.
- EXTENSIONES_410: el sitio nuevo no tiene PHP, así que cualquier URL con esa extensión es 410.
- PAGINAS_PROPIAS: existen en el sitio nuevo con la misma URL. Hoy no queda ninguna: el front
  aprobado no tiene contacto, quiénes somos ni términos (decisión del dueño, 04/11/2026).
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
    Redireccion("/site/quienes-somos/", "/"),
    Redireccion("/quienes-somos/", "/"),
    Redireccion("/contacto/", "/#contacto"),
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
    # El sitio ya no vende en línea: estos términos no aplican.
    "/terminos-y-condiciones/",
)

# Prefijos de WordPress sin equivalente: plugins, temas y la API REST. No incluyen
# `/wp-content/uploads/`: es una decisión aparte qué pasa con las imágenes subidas. (Las reglas de
# Apache hoy dan 410 a todo `/wp-content`; este mapa es la parte que ya se decidió.)
PREFIJOS_410: Final[tuple[str, ...]] = (
    "/wp-content/plugins/",
    "/wp-content/themes/",
    "/wp-json/",
)

# El sitio nuevo no tiene PHP (decisión del dueño, 05/11/2026): `/xmlrpc.php`, `/wp-login.php`, el
# viejo `/enviar.php` y cualquier otro `.php` son 410. Sin esta regla, el Apache del panel de
# hosting manda los `.php` a un FastCGI inactivo y responde 503, que los bots convierten en ruido
# de errores 5xx.
EXTENSIONES_410: Final[tuple[str, ...]] = (".php",)

# Páginas propias del sitio nuevo, en las mismas URL que WordPress (no se redirigen).
PAGINAS_PROPIAS: Final[tuple[str, ...]] = ()

# Sin destino todavía: falta contenido. Hoy no queda ninguna.
PENDIENTES: Final[tuple[str, ...]] = ()
