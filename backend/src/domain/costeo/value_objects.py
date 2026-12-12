# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del costeo: datos inmutables, enumeraciones y constantes."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CapacidadNormal:
    bolsas_por_mes: Decimal
    criterio: str  # nombre de la política que la calculó, p. ej. "promedio-movil-12"
    version: str  # huella de la historia y de la política; ver version_capacidad

    def __post_init__(self) -> None:
        if self.bolsas_por_mes <= 0:
            raise ValueError("la capacidad normal debe ser positiva")
        if not self.criterio or not self.version:
            raise ValueError("la capacidad normal necesita criterio y versión")


@dataclass(frozen=True, slots=True)
class ProduccionMensual:
    mes: str  # "AAAA-MM"
    bolsas: Decimal

    def __post_init__(self) -> None:
        if len(self.mes) != 7 or self.mes[4] != "-" or not self.mes.replace("-", "").isdigit():
            raise ValueError(f"mes con formato inválido: {self.mes!r}")
        if self.bolsas < 0:
            raise ValueError("la producción no puede ser negativa")


@dataclass(frozen=True, slots=True)
class RegistroTirada:
    periodo: str  # AAAA-MM
    fecha: date
    medida: str
    papel: str
    cantidad_buena: int
    cantidad_mala: int
    kilos_papel: Decimal
    kilos_buenos: Decimal
    kilos_malos: Decimal


@dataclass(slots=True)
class InformeDeCalidad:
    leidas: int = 0
    aceptadas: int = 0
    rechazos: Counter[str] = field(default_factory=Counter)

    @property
    def rechazadas(self) -> int:
        return sum(self.rechazos.values())

    def meses_cubiertos(self, registros: list[RegistroTirada]) -> int:
        return len({r.periodo for r in registros})


CERO = Decimal("0")
