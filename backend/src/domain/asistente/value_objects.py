# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del asistente: medidas escritas por el cliente y texto normalizado."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class MedidaEscrita:
    """Dimensiones en centímetros, en el orden en que las escribió el cliente."""

    dimensiones: tuple[Decimal, ...]

    def texto(self) -> str:
        return " x ".join(_formato(d) for d in self.dimensiones) + " cm"


def _formato(valor: Decimal) -> str:
    entero = valor == valor.to_integral_value()
    return str(int(valor)) if entero else format(valor, "f").replace(".", ",")


@dataclass(frozen=True, slots=True)
class TextoNormalizado:
    """`palabras` lleva las medidas como MARCADOR_MEDIDA, en el mismo orden que `medidas`."""

    original: str
    palabras: tuple[str, ...]
    medidas: tuple[MedidaEscrita, ...]
    cantidades: tuple[int, ...]
