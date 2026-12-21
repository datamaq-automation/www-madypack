# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/remuneraciones/value_objects.py
"""Objetos de valor de la remuneración: categoría, base horaria, escala salarial y costo laboral."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

BASES_HORARIAS = (184, 175, 150)


CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Categoria:
    numero: int

    def __post_init__(self) -> None:
        if self.numero <= 0:
            raise ValueError("la categoría debe ser un número positivo")


@dataclass(frozen=True, slots=True)
class BaseHoraria:
    horas: int

    def __post_init__(self) -> None:
        if self.horas not in BASES_HORARIAS:
            raise ValueError(f"la base horaria debe ser una de {BASES_HORARIAS}")


@dataclass(frozen=True, slots=True)
class EscalaSalarial:
    """Mensual por categoría, válido desde el mes indicado (vigencia por paritaria)."""

    desde: date
    mensuales: dict[int, Decimal]

    def mensual(self, categoria: Categoria) -> Decimal | None:
        return self.mensuales.get(categoria.numero)

    def hora(self, categoria: Categoria, base: BaseHoraria) -> Decimal | None:
        mensual = self.mensual(categoria)
        if mensual is None:
            return None
        return (mensual / Decimal(base.horas)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class CostoLaboral:
    """Costo de un puesto de una categoría en un mes, según una política salarial."""

    categoria: int
    mensual: Decimal
    hora: Decimal | None
    politica: str  # nombre de la política que lo calculó
    version: str  # huella de la fuente usada (ver politicas.version_fuente)
