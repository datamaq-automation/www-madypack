# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor de lectura de Xubio para precios: producto de venta y saldo de stock.

Movido desde productos.py y stock.py (#586, fase de precios); sin cambios de comportamiento.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Producto:
    codigo: str
    nombre: str | None
    unidad_medida: str | None
    categoria: str | None
    tasa_iva: str | None  # porcentaje tal como lo declara la fuente
    activo: bool | None
    productoid: int | None  # id de la réplica (productoid); no se inventa


@dataclass(frozen=True, slots=True)
class SaldoStock:
    nombre: str
    stock: Decimal | None
    activo: bool | None
