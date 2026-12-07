# SPDX-License-Identifier: AGPL-3.0-or-later
"""Saldo de stock de Xubio (productoStock). Solo lectura, sin valuación.

La réplica no trae productoid: el cruce con productos es por nombre. Lo que falta queda en None.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SaldoStock:
    nombre: str
    stock: Decimal | None
    activo: bool | None


class StockPort(Protocol):
    def saldos(self) -> list[SaldoStock]:
        """Todos los saldos que devuelve la fuente, sin filtrar."""
        ...

    def por_nombre(self, nombre: str) -> SaldoStock | None:
        """El saldo de ese producto (por nombre), o None."""
        ...
