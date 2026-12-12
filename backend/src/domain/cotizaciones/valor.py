# SPDX-License-Identifier: AGPL-3.0-or-later
"""Valor estimado de una cotización (SPEC 09). Sin dependencias de framework.

Los montos están en ARS y sin IVA. El valor se redondea a la centena.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from domain.catalogo.value_objects import Cantidad, Combinacion


@dataclass(frozen=True, slots=True)
class LineaPedido:
    """Una línea del pedido: qué bolsa y cuántas unidades."""

    combinacion: Combinacion
    cantidad: Cantidad


@dataclass(frozen=True, slots=True)
class ValorEstimado:
    """Valor estimado de una conversión: monto en ARS sin IVA, canal y origen del precio."""

    monto: Decimal
    canal: str
    origen: str
    # Versión de la lista de precios con la que se calculó
    # (ver infrastructure.composicion.fuente_costo_mas_margen.version_de).
    # Interna: no sale en ninguna respuesta pública. Vacía si la fuente no la informa.
    version: str = ""

    def __post_init__(self) -> None:
        if self.monto < 0:
            raise ValueError(f"el monto no puede ser negativo: {self.monto}")


def redondear_a_centena(monto: Decimal) -> Decimal:
    """Redondea al múltiplo de 100 más cercano; en el medio, hacia arriba."""
    return (monto / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP) * 100


def es_precio_utilizable(precio: Decimal) -> bool:
    """R11: un precio unitario se muestra solo si es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(Decimal("0.01"))
