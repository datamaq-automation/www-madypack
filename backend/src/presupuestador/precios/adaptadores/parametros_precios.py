"""Sección "precios" del archivo de parámetros: margen y cantidad de referencia.

Los mensajes nombran el parámetro y nunca su valor. `PENDIENTE` se rechaza.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from catalogo.opciones import CANTIDAD_MINIMA

MARGEN_MAXIMO = Decimal(10)


@dataclass(frozen=True, slots=True)
class ParametrosDePrecios:
    margen: Decimal
    cantidad_de_referencia: int

    @classmethod
    def desde_mapa(cls, datos: dict[str, Any]) -> ParametrosDePrecios:
        seccion = datos.get("precios")
        if not isinstance(seccion, dict):
            raise ValueError("falta la sección 'precios'")
        try:
            margen = Decimal(str(seccion["margen"]))
        except (KeyError, InvalidOperation):
            raise ValueError("falta o es inválido el parámetro 'margen'") from None
        if not 0 <= margen <= MARGEN_MAXIMO:
            raise ValueError("el parámetro 'margen' está fuera de rango (0 a 10)")
        referencia = seccion.get("cantidad_de_referencia")
        if isinstance(referencia, bool) or not isinstance(referencia, int):
            raise ValueError("falta o es inválido el parámetro 'cantidad_de_referencia'")
        if referencia < CANTIDAD_MINIMA:
            raise ValueError("'cantidad_de_referencia' no puede ser menor al mínimo de pedido")
        return cls(margen, referencia)
