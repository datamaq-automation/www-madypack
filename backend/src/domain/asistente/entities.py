# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entidades del asistente: la conversación y el paso de diálogo que la produce."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from domain.asistente.value_objects import (
    Respuesta,
    Slots,
)


@dataclass(frozen=True, slots=True)
class Conversacion:
    estado: str = "saludo"
    slots: Slots = field(default_factory=Slots)
    fallos: int = 0
    precio: Decimal | None = None
    motivo_derivacion: str | None = None
    # Mensajes recibidos: el caso de uso corta la conversación al llegar al máximo.
    mensajes: int = 0


@dataclass(frozen=True, slots=True)
class Paso:
    conversacion: Conversacion
    respuesta: Respuesta
