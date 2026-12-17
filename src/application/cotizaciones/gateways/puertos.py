# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos: lo que la aplicación necesita del exterior. Los adaptadores los implementan."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from domain.cotizaciones.ports import FuentePreciosGateway
from domain.cotizaciones.value_objects import LineaPedido, ValorEstimado


class EstrategiaValor(Protocol):
    """Cómo se estima el valor de un canal. Una estrategia por canal."""

    def estimar(
        self, lineas: Sequence[LineaPedido], precios: FuentePreciosGateway
    ) -> ValorEstimado | None:
        """None si no se puede estimar (por ejemplo, falta el precio de una línea)."""
        ...
