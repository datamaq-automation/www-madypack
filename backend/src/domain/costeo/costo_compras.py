# SPDX-License-Identifier: AGPL-3.0-or-later
"""Costo de materia prima de las compras de Xubio (formato v1). Solo lectura.

Salvo que la fuente diga lo contrario, es simulado: nunca se calcula ni publica un precio real.
El mapa insumo → SKU (#373) no está definido y aquí no se inventa.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CostoInsumo:
    codigo: str
    ultimo_costo_unitario: Decimal | None
    fecha_ultimo: date | None
    costo_promedio_ponderado: Decimal | None
    cantidad_total: Decimal | None
    comprobantes: int | None
    fuente: str


@dataclass(frozen=True, slots=True)
class CostoCompras:
    simulado: bool
    moneda: str | None
    insumos: tuple[CostoInsumo, ...]
    excepciones: tuple[
        tuple[str, str], ...
    ]  # (comprobante, motivo): facturas sin detalle, sin costo

    def costo_de(self, codigo: str) -> CostoInsumo | None:
        return next((i for i in self.insumos if i.codigo == codigo), None)

    def mapa_insumo_a_sku(self) -> None:
        """Pendiente: el mapa insumo → código de producto lo define el catálogo de Xubio (#373)."""
        return None
