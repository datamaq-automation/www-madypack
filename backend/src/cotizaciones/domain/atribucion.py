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

    Fuente: `utm_source`; si no llegó, el sitio de referencia; si tampoco, `directo`."""
    utm_source = _texto(datos.get("utm_source"), LARGO_FUENTE)
    referrer = _texto(datos.get("referrer"), LARGO_FUENTE)
    fuente = utm_source or referrer or FUENTE_DIRECTA
    gclid = _GCLID_VALIDO.sub("", (datos.get("gclid") or "").strip())[:LARGO_GCLID]
    return Atribucion(
        fuente=fuente,
        medio=_texto(datos.get("utm_medium"), LARGO_MEDIO),
        campana=_texto(datos.get("utm_campaign"), LARGO_CAMPANA),
        pagina_entrada=_texto(datos.get("pagina_entrada"), LARGO_PAGINA),
        gclid=gclid,
    )
