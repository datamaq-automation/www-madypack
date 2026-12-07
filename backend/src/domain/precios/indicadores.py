# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dos indicadores de margen, distintos y con la base en el nombre. No se mezclan.

- MargenDeContribucion: precio menos costo variable (sistema por variable/directo).
- MargenDeGanancia: precio menos costo completo (costo completo normalizado integral vigente).

Cada uno da monto y porcentaje, y el porcentaje dice su base: sobre precio o sobre costo.
Sin costo (o sin precio), el indicador es None: pendiente, nunca cero.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class BaseDelMargen(Enum):
    """Base sobre la que se aplica el margen fijo. El dueño fijó el costo completo (por defecto)."""

    COSTO_COMPLETO = "costo_completo"
    COSTO_VARIABLE = "costo_variable"
    PRECIO = "precio"


@dataclass(frozen=True, slots=True)
class MargenDeContribucion:
    precio: Decimal
    costo_variable: Decimal

    @property
    def monto(self) -> Decimal:
        return self.precio - self.costo_variable

    def porcentaje_sobre_precio(self) -> Decimal:
        return self.monto / self.precio

    def porcentaje_sobre_costo(self) -> Decimal:
        return self.monto / self.costo_variable


@dataclass(frozen=True, slots=True)
class MargenDeGanancia:
    precio: Decimal
    costo_completo: Decimal

    @property
    def monto(self) -> Decimal:
        return self.precio - self.costo_completo

    def porcentaje_sobre_precio(self) -> Decimal:
        return self.monto / self.precio

    def porcentaje_sobre_costo(self) -> Decimal:
        return self.monto / self.costo_completo


def margen_de_contribucion(
    precio: Decimal | None, costo_variable: Decimal | None
) -> MargenDeContribucion | None:
    if precio is None or costo_variable is None or precio <= 0 or costo_variable <= 0:
        return None
    return MargenDeContribucion(precio, costo_variable)


def margen_de_ganancia(
    precio: Decimal | None, costo_completo: Decimal | None
) -> MargenDeGanancia | None:
    if precio is None or costo_completo is None or precio <= 0 or costo_completo <= 0:
        return None
    return MargenDeGanancia(precio, costo_completo)
