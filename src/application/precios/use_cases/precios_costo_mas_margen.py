# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/use_cases/precios_costo_mas_margen.py
"""Fuente de precios por costo + margen: implementa el puerto FuentePrecios del formulario.

Para una cotización usa la cantidad real de la línea. Para la lista fija (por ejemplo la de Xubio)
usa la cantidad de referencia. Sin costo (formato fuera de máquina, manija o logo sin cargar) no hay
precio: devuelve None y nunca inventa un valor.
"""

from __future__ import annotations

from decimal import Decimal

from src.domain.compartido.value_objects import Cantidad, Catalogo, Combinacion
from src.domain.precios.services import (
    BASE_POR_DEFECTO,
    BASES_DEL_MARGEN,
    CostoDeLaCombinacion,
    precio_con_margen,
    precio_valido,
)


class PreciosCostoMasMargenUseCase:
    origen = "costo-mas-margen"

    def __init__(
        self,
        costos: CostoDeLaCombinacion,
        margen: Decimal,
        cantidad_de_referencia: int,
        base_margen: str = BASE_POR_DEFECTO,
        version: str = "",
    ) -> None:
        if cantidad_de_referencia <= 0:
            raise ValueError("la cantidad de referencia debe ser positiva")
        if margen < 0:
            raise ValueError("el margen no puede ser negativo")
        if base_margen not in BASES_DEL_MARGEN:
            raise ValueError("la base del margen debe ser 'variable' o 'completo'")
        self._costos = costos
        self._margen = margen
        self._referencia = cantidad_de_referencia
        self._base = base_margen
        # Versión de la lista (ver infrastructure.composicion.fuente_costo_mas_margen.version_de).
        # Sin margen ni costos.
        self.version = version

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        return self._precio(combinacion, cantidad.unidades)

    def execute(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        return self.precio_unitario(combinacion, cantidad)

    def lista_de_precios(self, catalogo: Catalogo) -> dict[Combinacion, Decimal | None]:
        """Precio unitario de las combinaciones del catálogo con la cantidad de referencia."""
        return {c: self._precio(c, self._referencia) for c in catalogo.combinaciones()}

    def _precio(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        if self._base == "completo":
            costo = self._costos.costo_completo(combinacion, bolsas)
        else:
            costo = self._costos.costo_variable(combinacion, bolsas)
        if costo is None:
            return None
        precio = precio_con_margen(costo, self._margen)
        # R11: un precio inválido se trata como «sin precio», nunca se muestra.
        return precio if precio_valido(precio, costo) else None


PreciosCostoMasMargen = PreciosCostoMasMargenUseCase
