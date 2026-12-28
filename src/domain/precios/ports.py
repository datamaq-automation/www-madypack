# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/ports.py
"""Puertos de lectura de Xubio para precios: productos de venta y saldos de stock.

Movido desde productos.py y stock.py (#586, fase de precios); sin cambios de comportamiento.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol

from src.domain.precios.value_objects import Producto, SaldoStock


class ProductosRepository(Protocol):
    def listar(self) -> list[Producto]:
        """Todos los productos de venta que devuelve la fuente."""
        ...

    def por_codigo(self, codigo: str) -> Producto | None:
        """El producto con ese código, o None si no existe."""
        ...


class StockRepository(Protocol):
    def saldos(self) -> list[SaldoStock]:
        """Todos los saldos que devuelve la fuente, sin filtrar."""
        ...

    def por_nombre(self, nombre: str) -> SaldoStock | None:
        """El saldo de ese producto (por nombre), o None."""
        ...


class FuenteDeValoresGateway(Protocol):
    def contenido(self, clave: str, fecha: date) -> str | None:
        """El contenido vigente de la clave en esa fecha, o None si no hay (pendiente)."""
        ...
