# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos de clientes y presupuestos de Xubio (sin cablear a la cotización).

Los datos del cliente son mínimos: nombre e identificación fiscal, nunca datos personales de más.
Crear un presupuesto es idempotente por referencia (la clave externa de la bandeja de salida).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Cliente:
    nombre: str
    identificacion: str


@dataclass(frozen=True, slots=True)
class LineaDePresupuesto:
    codigo: str
    cantidad: int
    precio_neto: Decimal


@dataclass(frozen=True, slots=True)
class Presupuesto:
    referencia: str
    cliente_id: str
    lineas: tuple[LineaDePresupuesto, ...]


class ClientesPort(Protocol):
    def crear(self, cliente: Cliente) -> str:
        """Crea el cliente y devuelve su id en Xubio."""
        ...

    def buscar(self, identificacion: str) -> str | None:
        """Id del cliente con esa identificación, o None si no existe."""
        ...


class PresupuestosPort(Protocol):
    def crear(self, presupuesto: Presupuesto) -> str:
        """Crea el presupuesto y devuelve su id. Misma referencia, mismo id."""
        ...
