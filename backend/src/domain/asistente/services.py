# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de dominio del asistente: morfología de palabras y enmascarado de datos de contacto."""

from __future__ import annotations

import re
from typing import Final

MARCA_CORREO: Final = "<correo>"


MARCA_TELEFONO: Final = "<telefono>"


_CORREO: Final = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


# Ocho o más dígitos, con espacios, guiones o paréntesis en el medio y un «+» opcional. El punto
# no separa: «10.000.000» es una cantidad, no un teléfono.
_TELEFONO: Final = re.compile(r"\+?\(?\d(?:[\s()-]*\d){7,}")


def enmascarar(texto: str) -> str:
    return _TELEFONO.sub(MARCA_TELEFONO, _CORREO.sub(MARCA_CORREO, texto))


_LARGO_MINIMO: Final = 4


_VOCALES: Final = "aeiou"


def raiz(palabra: str) -> str:
    """Raíz de una palabra ya normalizada (minúsculas, sin tildes). Las cortas quedan igual."""
    if len(palabra) < _LARGO_MINIMO or not palabra.isalpha():
        return palabra
    return _sin_genero(_sin_diminutivo(_sin_plural(palabra)))


def _sin_plural(palabra: str) -> str:
    if palabra.endswith("es") and len(palabra) > 4 and palabra[-3] not in _VOCALES:
        return palabra[:-2]  # papeles -> papel, colores -> color
    if palabra.endswith("s") and palabra[-2] in _VOCALES:
        return palabra[:-1]  # bolsas -> bolsa
    return palabra


def _sin_diminutivo(palabra: str) -> str:
    for sufijo in ("ita", "ito"):
        if palabra.endswith(sufijo) and len(palabra) > len(sufijo) + 2:
            base = palabra[: -len(sufijo)]
            # blanquita -> blanc(a), chiquita -> chic(a)
            return (base[:-2] + "c" if base.endswith("qu") else base) + sufijo[-1]
    return palabra


def _sin_genero(palabra: str) -> str:
    if len(palabra) > _LARGO_MINIMO and palabra[-1] in "aoe":
        return palabra[:-1]
    return palabra
