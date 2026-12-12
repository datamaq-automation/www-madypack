# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de dominio del asistente: morfología, enmascarado y lectura de números escritos."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

_UNIDADES: Final[dict[str, int]] = {
    "cero": 0,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "veintiun": 21,
    "veintiuno": 21,
    "veintiuna": 21,
    "veintidos": 22,
    "veintitres": 23,
    "veinticuatro": 24,
    "veinticinco": 25,
    "veintiseis": 26,
    "veintisiete": 27,
    "veintiocho": 28,
    "veintinueve": 29,
}


_ARTICULOS: Final = frozenset({"un", "uno", "una"})


_DECENAS: Final[dict[str, int]] = {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
}


_CENTENAS: Final[dict[str, int]] = {
    "cien": 100,
    "ciento": 100,
    **{
        f"{raiz}{fin}": valor
        for raiz, valor in (
            ("doscient", 200),
            ("trescient", 300),
            ("cuatrocient", 400),
            ("quinient", 500),
            ("seiscient", 600),
            ("setecient", 700),
            ("ochocient", 800),
            ("novecient", 900),
        )
        for fin in ("os", "as")
    },
}


_SIMPLES: Final[dict[str, int]] = {**_UNIDADES, **_DECENAS, **_CENTENAS}


_MULTIPLICADORES: Final[dict[str, int]] = {"mil": 1000, "millon": 1_000_000, "millones": 1_000_000}


def es_palabra_numerica(palabra: str) -> bool:
    return palabra in _SIMPLES or palabra in _MULTIPLICADORES or palabra in _ARTICULOS


def leer_numero(palabras: Sequence[str], inicio: int = 0) -> tuple[int, int] | None:
    """(valor, palabras consumidas) del número que empieza en `inicio`, o None si no hay uno."""
    total, actual, i, visto = 0, 0, inicio, False
    while i < len(palabras):
        palabra = palabras[i]
        siguiente = palabras[i + 1] if i + 1 < len(palabras) else ""
        if palabra in _SIMPLES:
            actual, visto = actual + _SIMPLES[palabra], True
        elif palabra in _ARTICULOS and siguiente in _MULTIPLICADORES:
            actual, visto = actual + 1, True
        elif palabra == "y" and visto and actual % 10 == 0 and siguiente in _UNIDADES:
            pass
        elif palabra in _MULTIPLICADORES:
            total, actual = _multiplicar(total, actual, _MULTIPLICADORES[palabra])
            visto = True
        else:
            break
        i += 1
    if not visto:
        return None
    return total + actual, i - inicio


def _multiplicar(total: int, actual: int, factor: int) -> tuple[int, int]:
    """«dos mil» suma al total; «un millon» multiplica todo lo anterior."""
    if factor == 1000:
        return total + max(actual, 1) * factor, 0
    return (total + max(actual, 1)) * factor, 0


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
