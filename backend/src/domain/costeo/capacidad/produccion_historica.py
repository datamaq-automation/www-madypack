# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de la producción histórica: bolsas buenas producidas por mes (agregado, sin clientes).

Quién la entrega (archivo fuera del repo hoy; parte diario o Xubio a futuro) es un adaptador.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ProduccionMensual:
    mes: str  # "AAAA-MM"
    bolsas: Decimal

    def __post_init__(self) -> None:
        if len(self.mes) != 7 or self.mes[4] != "-" or not self.mes.replace("-", "").isdigit():
            raise ValueError(f"mes con formato inválido: {self.mes!r}")
        if self.bolsas < 0:
            raise ValueError("la producción no puede ser negativa")


class ProduccionHistorica(Protocol):
    def meses(self) -> list[ProduccionMensual]:
        """Historia completa disponible. Lista vacía si no hay datos cargados."""
        ...
