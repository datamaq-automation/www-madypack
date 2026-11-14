"""Política de precio costo + margen (SPEC 12): precio = costo variable x (1 + margen).

El costo variable es el piso de precio (SPEC 11). El margen es una fracción (0.30 = 30 %). El precio
sale sin IVA, en pesos y con centavos, redondeado mitad hacia arriba.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from catalogo.valores import Combinacion

ESCALA_DEL_PRECIO = Decimal("0.01")


def precio_con_margen(costo_variable: Decimal, margen: Decimal) -> Decimal:
    if costo_variable <= 0:
        raise ValueError("el costo variable debe ser positivo")
    if margen < 0:
        raise ValueError("el margen no puede ser negativo")
    return (costo_variable * (1 + margen)).quantize(ESCALA_DEL_PRECIO, rounding=ROUND_HALF_UP)


class CostoDeLaCombinacion(Protocol):
    """Puerto: de dónde sale el costo variable de una bolsa (lo implementa el costeo)."""

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo variable por bolsa buena en una tirada de `bolsas`, o None si no se puede."""
        ...
