# SPDX-License-Identifier: AGPL-3.0-or-later
"""Política de precio costo + margen (SPEC 12): precio = base x (1 + margen).

La base es el costo completo o el variable, según `base_margen` (decisión del dueño, 23/11/2026: el
margen se aplica sobre el costo COMPLETO, contra la recomendación del SPEC 11). El costo variable
queda como dato informativo (piso de contribución). El margen es una fracción (0.30 = 30 %). El
precio sale sin IVA, en pesos y con centavos, redondeado mitad hacia arriba.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from domain.catalogo.value_objects import Combinacion

ESCALA_DEL_PRECIO = Decimal("0.01")
BASES_DEL_MARGEN = ("variable", "completo")
BASE_POR_DEFECTO = "completo"


def precio_con_margen(costo_base: Decimal, margen: Decimal) -> Decimal:
    """Precio = costo base x (1 + margen). La base la elige el llamador (`base_margen`)."""
    if costo_base <= 0:
        raise ValueError("el costo base debe ser positivo")
    if margen < 0:
        raise ValueError("el margen no puede ser negativo")
    return (costo_base * (1 + margen)).quantize(ESCALA_DEL_PRECIO, rounding=ROUND_HALF_UP)


def precio_de_centavos(precio: Decimal) -> bool:
    """R11: un precio utilizable es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(ESCALA_DEL_PRECIO)


def precio_valido(precio: Decimal, costo_base: Decimal) -> bool:
    """R11: además de `precio_de_centavos`, el precio no queda debajo del costo base redondeado
    a centavos (piso de contribución: el margen nunca es negativo)."""
    piso = costo_base.quantize(ESCALA_DEL_PRECIO, rounding=ROUND_HALF_UP)
    return precio_de_centavos(precio) and precio >= piso


class CostoDeLaCombinacion(Protocol):
    """Puerto: de dónde salen los costos de una bolsa (lo implementa el costeo)."""

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo variable por bolsa buena en una tirada de `bolsas`, o None si no se puede."""
        ...

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo completo (variable + mano de obra fija absorbida) por bolsa buena, o None."""
        ...
