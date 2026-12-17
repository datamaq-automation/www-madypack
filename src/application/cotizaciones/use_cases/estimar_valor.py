# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caso de uso: estimar el valor de una conversión por canal (SPEC 09)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from application.cotizaciones.gateways import EstrategiaValor
from domain.cotizaciones.ports import FuentePreciosGateway
from domain.cotizaciones.value_objects import LineaPedido, ValorEstimado


class CanalSinEstrategia(LookupError):
    """No hay estrategia registrada para ese canal."""


class EstimarValorConversion:
    """Elige la estrategia del canal y la aplica con la fuente de precios inyectada."""

    def __init__(
        self, estrategias: Mapping[str, EstrategiaValor], precios: FuentePreciosGateway
    ) -> None:
        self._estrategias = dict(estrategias)
        self._precios = precios

    def ejecutar(self, canal: str, lineas: Sequence[LineaPedido]) -> ValorEstimado | None:
        estrategia = self._estrategias.get(canal)
        if estrategia is None:
            raise CanalSinEstrategia(canal)
        return estrategia.estimar(lineas, self._precios)
