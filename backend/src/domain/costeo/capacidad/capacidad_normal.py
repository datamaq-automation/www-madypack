# SPDX-License-Identifier: AGPL-3.0-or-later
"""Capacidad normal: bolsas por mes que el costo normalizado reparte (value object).

Sin dependencias: la calcula una política a partir de la producción histórica. Nunca se fija a mano
en el código. Si no hay historia suficiente, no hay capacidad (pendiente del dueño).
"""

from __future__ import annotations

from dataclasses import dataclass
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
