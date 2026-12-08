# SPDX-License-Identifier: AGPL-3.0-or-later
"""Producto de venta leído de Xubio (ProductoVentaBean). Solo lectura.

El código es el vínculo con el SKU propio. Un campo que la fuente no trae queda en None.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Producto:
    codigo: str
    nombre: str | None
    unidad_medida: str | None
    categoria: str | None
    tasa_iva: str | None  # porcentaje tal como lo declara la fuente
    activo: bool | None
    productoid: int | None  # id de la réplica (productoid); no se inventa


class ProductosPort(Protocol):
    def listar(self) -> list[Producto]:
        """Todos los productos de venta que devuelve la fuente."""
        ...

    def por_codigo(self, codigo: str) -> Producto | None:
        """El producto con ese código, o None si no existe."""
        ...
