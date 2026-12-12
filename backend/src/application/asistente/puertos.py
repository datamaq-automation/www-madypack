# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos del asistente (SPEC 20). Las implementaciones se arman en la composición."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Protocol

from domain.asistente.entities import Conversacion
from domain.asistente.value_objects import Slots


class CotizadorDePedido(Protocol):
    def precio(self, slots: Slots) -> Decimal | None:
        """Precio total del pedido en ARS sin IVA, calculado por el motor de precios con los
        slots ya validados. None si el pedido no tiene precio. Nunca lanza."""
        ...


class RepositorioConversaciones(Protocol):
    def guardar(self, id: str, conversacion: Conversacion, momento: datetime) -> None:
        """Crea o reemplaza la conversación. Solo estado y datos del catálogo: sin texto libre."""
        ...

    def obtener(self, id: str) -> Conversacion | None: ...

    def registrar_no_entendido(self, texto: str, momento: datetime) -> None:
        """Guarda un mensaje no entendido, ya enmascarado, sin id de conversación ni IP."""
        ...


class Reloj(Protocol):
    def ahora(self) -> datetime: ...
