# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/parametros_precios.py
"""Sección "precios" del archivo de parámetros: margen y cantidad de referencia.

Los mensajes nombran el parámetro y nunca su valor. `PENDIENTE` se rechaza.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from src.domain.precios.services import BASE_POR_DEFECTO, BASES_DEL_MARGEN

MARGEN_MAXIMO = Decimal(10)


@dataclass(frozen=True, slots=True)
class ParametrosPreciosGateway:
    margen: Decimal
    cantidad_de_referencia: int
    base_margen: str = BASE_POR_DEFECTO

    @classmethod
    def desde_mapa(cls, datos: dict[str, Any], cantidad_minima: int) -> ParametrosPreciosGateway:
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
        if referencia < cantidad_minima:
            raise ValueError("'cantidad_de_referencia' no puede ser menor al mínimo de pedido")
        base = seccion.get("base_margen", BASE_POR_DEFECTO)
        if base not in BASES_DEL_MARGEN:
            raise ValueError("'base_margen' debe ser 'variable' o 'completo'")
        return cls(margen, referencia, base)
