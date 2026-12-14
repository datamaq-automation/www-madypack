# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reglas de margen, redondeo, IVA y piso de contribución para precios de SKU."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

MARGEN_MINIMO = Decimal("0")
MARGEN_MAXIMO = Decimal(
    "0.30"
)  # rango del margen de ganancia (sobre costo completo), según el dueño


@dataclass(frozen=True, slots=True)
class ParametrosDeMargen:
    """Margen fijo con piso y techo, y decimales del redondeo. Vienen del repositorio de valores."""

    margen: Decimal
    piso: Decimal
    techo: Decimal
    decimales: int = 2

    def __post_init__(self) -> None:
        for nombre, valor in (("margen", self.margen), ("piso", self.piso), ("techo", self.techo)):
            if not (MARGEN_MINIMO <= valor <= MARGEN_MAXIMO):
                raise ValueError(
                    f"el {nombre} de ganancia debe estar entre 0 % y 30 % (recibido {valor})"
                )
        if not (self.piso <= self.techo):
            raise ValueError("el piso no puede superar al techo del margen")
        if self.decimales < 0:
            raise ValueError("los decimales del redondeo no pueden ser negativos")

    @property
    def margen_aplicado(self) -> Decimal:
        return min(max(self.margen, self.piso), self.techo)


def precio_neto(costo: Decimal, parametros: ParametrosDeMargen) -> Decimal:
    """Precio neto sin IVA: costo por (1 + margen acotado), redondeado a los decimales."""
    bruto = costo * (Decimal(1) + parametros.margen_aplicado)
    return bruto.quantize(Decimal(1).scaleb(-parametros.decimales), rounding=ROUND_HALF_UP)


def con_iva(neto: Decimal, alicuota: Decimal) -> Decimal:
    """Precio para presentar con IVA. Solo presentación: el neto es el que se guarda."""
    return (neto * (Decimal(1) + alicuota)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def precio_con_piso_de_contribucion(precio: Decimal, costo_variable: Decimal) -> Decimal:
    """Protección técnica: el precio no queda por debajo del costo variable."""
    return max(precio, costo_variable)


def precio_de_sku(
    costo: Decimal | None,
    parametros: ParametrosDeMargen | None,
    costo_variable: Decimal | None = None,
) -> Decimal | None:
    """Precio neto del SKU. Sin costo o sin margen cargado, pendiente (None): nunca cero.

    Con costo variable, el piso de contribución aplica (el precio no baja de ese costo).
    Sin costo variable, el piso espera ese dato.
    """
    if costo is None or parametros is None:
        return None
    neto = precio_neto(costo, parametros)
    if costo_variable is None:
        return neto
    return precio_con_piso_de_contribucion(neto, costo_variable)
