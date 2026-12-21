# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/estrategia_formulario.py
"""Estrategias de valor por canal (SPEC 09). Por ahora, solo el formulario."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from decimal import Decimal

from src.domain.compartido.value_objects import Combinacion
from src.domain.cotizaciones.entities import CANAL_FORMULARIO
from src.domain.cotizaciones.ports import FuentePreciosGateway
from src.domain.cotizaciones.services import redondear_a_centena
from src.domain.cotizaciones.value_objects import LineaPedido, ValorEstimado

log = logging.getLogger(__name__)


class EstrategiaFormularioGateway:
    """Valor del pedido: suma de cantidad por precio unitario.

    Las líneas con cantidad cero no cuentan.

    Si falta el precio de alguna línea, no inventa un valor: devuelve None y registra
    qué combinaciones no tienen precio.
    """

    def estimar(
        self, lineas: Sequence[LineaPedido], precios: FuentePreciosGateway
    ) -> ValorEstimado | None:
        total = Decimal(0)
        faltantes: list[Combinacion] = []
        for linea in lineas:
            if linea.cantidad.unidades == 0:
                continue
            precio = precios.precio_unitario(linea.combinacion, linea.cantidad)
            if precio is None:
                faltantes.append(linea.combinacion)
                continue
            total += precio * linea.cantidad.unidades
        if faltantes:
            log.warning("sin precio para %d línea(s): %s", len(faltantes), faltantes)
            return None
        # `version` es opcional en la fuente: las que no la informan (p. ej. Xubio) quedan "".
        return ValorEstimado(
            monto=redondear_a_centena(total),
            canal=CANAL_FORMULARIO,
            origen=precios.origen,
            version=getattr(precios, "version", ""),
        )
