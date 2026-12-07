# SPDX-License-Identifier: AGPL-3.0-or-later
"""Registro normalizado de una tirada y el informe de calidad de su importación (solo conteos).

Sin nombres ni datos personales: el registro guarda solo lo que el costeo necesita.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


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
