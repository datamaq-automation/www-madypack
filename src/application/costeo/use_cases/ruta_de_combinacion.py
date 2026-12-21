# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/use_cases/ruta_de_combinacion.py
"""Ruta por defecto de cada combinación del catálogo, y costo de la bolsa desde su ruta."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.application.costeo.mappers.combinacion import (
    CON_LOGO as CON_LOGO,
)
from src.application.costeo.mappers.combinacion import (
    CON_MANIJA as CON_MANIJA,
)
from src.application.costeo.mappers.combinacion import (
    RUTAS_CON_CORTE_E1 as RUTAS_CON_CORTE_E1,
)
from src.application.costeo.mappers.combinacion import (
    UNIDAD_CORTE_E1 as UNIDAD_CORTE_E1,
)
from src.application.costeo.mappers.combinacion import (
    costo_corte_e1 as costo_corte_e1,
)
from src.application.costeo.mappers.combinacion import (
    costo_de_bolsa_por_ruta as costo_de_bolsa_por_ruta,
)
from src.application.costeo.mappers.combinacion import (
    nombre_ruta_por_defecto as nombre_ruta_por_defecto,
)
from src.domain.compartido.value_objects import Combinacion
from src.domain.costeo.ports import RepositorioDeRutasLectura as RepositorioDeRutasLectura


class CalcularCostoRutaUseCase:
    def __init__(self, rutas: RepositorioDeRutasLectura) -> None:
        self._rutas = rutas

    def execute(
        self,
        combinacion: Combinacion,
        fecha: date,
        *,
        corte_e1_por_bolsa: Decimal | None = None,
    ) -> Decimal | None:
        return costo_de_bolsa_por_ruta(
            combinacion, fecha, self._rutas, corte_e1_por_bolsa=corte_e1_por_bolsa
        )
