# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/estimar_valor.py
"""Caso de uso: estimar el valor de una conversión por canal (SPEC 09)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.domain.cotizaciones.exceptions import CanalSinEstrategia
from src.domain.cotizaciones.ports import EstrategiaValorGateway, FuentePreciosGateway
from src.domain.cotizaciones.value_objects import LineaPedido, ValorEstimado


class EstimarValorConversionUseCase:
    """Elige la estrategia del canal y la aplica con la fuente de precios inyectada."""

    def __init__(
        self, estrategias: Mapping[str, EstrategiaValorGateway], precios: FuentePreciosGateway
    ) -> None:
        self._estrategias = dict(estrategias)
        self._precios = precios

    def execute(self, canal: str, lineas: Sequence[LineaPedido]) -> ValorEstimado | None:
        estrategia = self._estrategias.get(canal)
        if estrategia is None:
            raise CanalSinEstrategia(canal)
        return estrategia.estimar(lineas, self._precios)
