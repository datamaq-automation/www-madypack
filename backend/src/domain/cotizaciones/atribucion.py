# SPDX-License-Identifier: AGPL-3.0-or-later
"""Origen de una cotización: de dónde vino la visita (fuente, medio, campaña, página de entrada y
clic de Google Ads). Funciones puras: sin HTTP, sin base de datos.

Distinto de la columna `origen` (prueba / sin-marcar), que marca el entorno de la cotización y
no el canal de la visita.

Los valores se guardan como llegan, sin HTML, recortados a un largo máximo. Cualquier salida en
HTML tiene que escaparlos. Hoy no hay ninguna."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from domain.cotizaciones.value_objects import IA_DOMINIOS

LARGO_FUENTE: Final = 100
LARGO_MEDIO: Final = 100
LARGO_CAMPANA: Final = 200
LARGO_PAGINA: Final = 300
LARGO_GCLID: Final = 200

# Caracteres de control fuera; el resto se guarda tal cual.
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# Google Ads usa solo letras, números, guion y guion bajo en el gclid.
_GCLID_VALIDO = re.compile(r"[^A-Za-z0-9_-]")

FUENTE_DIRECTA: Final = "directo"

_GOOGLE = re.compile(r"google\.[a-z]{2,3}(\.[a-z]{2})?")
_BUSCADORES_REFERRER: Final = {
    "bing.com": "bing",
    "duckduckgo.com": "duckduckgo",
    "yahoo.com": "yahoo",
    "ecosia.org": "ecosia",
}
_REDES_REFERRER: Final = {"facebook.com": "facebook", "instagram.com": "instagram"}


def _es_o_subdominio(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


def normalizar_referrer(host: str) -> tuple[str, str]:
    """(fuente, medio) de un sitio de referencia crudo. Sin `www.`; buscadores conocidos como
    medio `organic`, redes (incluye `l.`, `lm.`, `m.`) como `social` y chats de IA como `ia`.
    Lo desconocido queda como el host y sin medio. Las fuentes salen en las listas de `canales`,
    así el canal no cambia."""
    limpio = _CONTROL.sub("", (host or "").strip().lower()).rstrip(".")
    limpio = limpio.removeprefix("www.")
    if any(_es_o_subdominio(limpio, d) for d in IA_DOMINIOS):
        return limpio, "ia"
    if _GOOGLE.fullmatch(limpio):
        return "google", "organic"
    for dominio, nombre in _BUSCADORES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "organic"
    for dominio, nombre in _REDES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "social"
    return limpio, ""


@dataclass(frozen=True, slots=True)
class Atribucion:
    fuente: str = ""
    medio: str = ""
    campana: str = ""
    pagina_entrada: str = ""
    gclid: str = ""


def _texto(valor: str | None, largo: int) -> str:
    limpio = _CONTROL.sub("", (valor or "").strip())
    return limpio[:largo]


def atribucion_desde(datos: Mapping[str, str]) -> Atribucion:
    """Arma el origen desde los campos que manda el formulario:
    `utm_source`, `utm_medium`, `utm_campaign`, `gclid`, `pagina_entrada` y `referrer` (solo el
    nombre del sitio de referencia, sin ruta ni parámetros).

    Fuente: `utm_source`; si no llegó, el sitio de referencia normalizado (con su medio, si no
    llegó `utm_medium`); si tampoco, `directo`."""
    utm_source = _texto(datos.get("utm_source"), LARGO_FUENTE)
    referrer = _texto(datos.get("referrer"), LARGO_FUENTE)
    medio_referrer = ""
    if utm_source:
        fuente = utm_source
    elif referrer:
        fuente, medio_referrer = normalizar_referrer(referrer)
    else:
        fuente = FUENTE_DIRECTA
    gclid = _GCLID_VALIDO.sub("", (datos.get("gclid") or "").strip())[:LARGO_GCLID]
    return Atribucion(
        fuente=fuente,
        medio=_texto(datos.get("utm_medium"), LARGO_MEDIO) or medio_referrer,
        campana=_texto(datos.get("utm_campaign"), LARGO_CAMPANA),
        pagina_entrada=_texto(datos.get("pagina_entrada"), LARGO_PAGINA),
        gclid=gclid,
    )
