# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del catálogo: medida, cantidad y combinación de bolsa.

Validan contra las opciones de `catalogo.value_objects`. Una combinación válida es la clave
para buscar un precio (papel + manija + medida + logo).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from domain.catalogo.value_objects import (
    CANTIDAD_MAXIMA,
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    TEXTOS_ANTERIORES,
)


@dataclass(frozen=True, slots=True)
class Medida:
    """Una medida del catálogo, en el texto que muestra el formulario (ancho x fuelle x largo)."""

    texto: str

    def __post_init__(self) -> None:
        # Compatibilidad: un texto anterior (p. ej. de una cotización guardada) se lleva al actual.
        if self.texto in TEXTOS_ANTERIORES:
            object.__setattr__(self, "texto", TEXTOS_ANTERIORES[self.texto])
        if self.texto not in MEDIDAS:
            raise ValueError(f"medida fuera de catálogo: {self.texto!r}")


@dataclass(frozen=True, slots=True)
class Cantidad:
    """Unidades de una línea. Cero es válido; negativas o por encima del tope, no."""

    unidades: int

    def __post_init__(self) -> None:
        if not 0 <= self.unidades <= CANTIDAD_MAXIMA:
            raise ValueError(f"cantidad fuera de rango: {self.unidades}")


@dataclass(frozen=True, slots=True)
class Combinacion:
    """Una bolsa del catálogo: papel, manija, medida y logo, todos dentro de sus opciones."""

    papel: str
    manija: str
    medida: Medida
    logo: str

    def __post_init__(self) -> None:
        _exigir("papel", self.papel, PAPELES)
        _exigir("manija", self.manija, MANIJAS)
        _exigir("logo", self.logo, LOGOS)


def _exigir(campo: str, valor: str, opciones: tuple[str, ...]) -> None:
    if valor not in opciones:
        raise ValueError(f"{campo} fuera de catálogo: {valor!r}")


def todas_las_combinaciones() -> Iterator[Combinacion]:
    """Las combinaciones válidas del catálogo: 10 medidas x 2 manijas x 2 papeles x 2 logos."""
    for papel in PAPELES:
        for manija in MANIJAS:
            for texto in MEDIDAS:
                for logo in LOGOS:
                    yield Combinacion(papel, manija, Medida(texto), logo)
