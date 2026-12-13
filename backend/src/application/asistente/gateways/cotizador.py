# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto del asistente al motor de precios (SPEC 20). Lo arma la composición."""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from domain.asistente.value_objects import Slots


class CotizadorDePedido(Protocol):
    def precio(self, slots: Slots) -> Decimal | None:
        """Precio total del pedido en ARS sin IVA, calculado por el motor de precios con los
        slots ya validados. None si el pedido no tiene precio. Nunca lanza."""
        ...
