# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/use_cases/costo_de_combinacion.py
"""Costo variable por bolsa de una combinación del catálogo (SPEC 11, SPEC 12)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from src.application.costeo.mappers.combinacion import (
    _ANCHO_DE_MAQUINA_MM as _ANCHO_DE_MAQUINA_MM,
)
from src.application.costeo.mappers.combinacion import (
    _ANCHO_REAL_MM as _ANCHO_REAL_MM,
)
from src.application.costeo.mappers.combinacion import (
    CON_LOGO as CON_LOGO,
)
from src.application.costeo.mappers.combinacion import (
    CON_MANIJA as CON_MANIJA,
)
from src.application.costeo.mappers.combinacion import (
    formato_de_combinacion as formato_de_combinacion,
)
from src.domain.compartido.value_objects import Combinacion
from src.domain.costeo.ports import ParametrosCombinacionRepository
from src.domain.costeo.services import Costeador, CostoPorBolsa


class CostoDeCombinacionUseCase:
    def __init__(self, costeador: Costeador, parametros: ParametrosCombinacionRepository) -> None:
        self._costeador = costeador
        self._p = parametros

    def execute(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return self.costo_completo(combinacion, bolsas)

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo variable de una bolsa buena en una tirada de `bolsas`, o None si no se puede."""
        return self._costo(combinacion, bolsas, lambda c: c.costo_variable)

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo completo (variable + mano de obra fija absorbida) por bolsa buena, o None."""
        return self._costo(combinacion, bolsas, lambda c: c.costo_estandar)

    def _costo(
        self, combinacion: Combinacion, bolsas: int, elegir: Callable[[CostoPorBolsa], Decimal]
    ) -> Decimal | None:
        extras = self._extras(combinacion)
        if extras is None:
            return None
        formato = formato_de_combinacion(combinacion, self._p.gramaje(combinacion.papel))
        try:
            costo = self._costeador.costear(formato, self._p.maquina(), bolsas)
        except ValueError:
            return None
        return elegir(costo) + extras

    def _extras(self, combinacion: Combinacion) -> Decimal | None:
        total = Decimal(0)
        if combinacion.manija == CON_MANIJA:
            manija = self._p.costo_manija_por_bolsa()
            if manija is None:
                return None
            total += manija
        if combinacion.logo == CON_LOGO:
            logo = self._p.costo_logo_por_bolsa()
            if logo is None:
                return None
            total += logo
        return total


CostoDeCombinacion = CostoDeCombinacionUseCase
