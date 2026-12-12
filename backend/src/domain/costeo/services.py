# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios del costeo: papel, pegamento, mano de obra, sistemas de costo, rutas y vigencias."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from domain.costeo.value_objects import (
    CENTAVO,
    CERO,
    Ruta,
)


def financieros_por_bolsa(
    importe_mensual: Decimal | None, bolsas_por_mes: Decimal | None
) -> Decimal | None:
    """Gastos financieros por bolsa: importe mensual / capacidad normal. None si falta algo."""
    if importe_mensual is None or bolsas_por_mes is None:
        return None
    if importe_mensual < 0:
        raise ValueError("un gasto financiero mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (importe_mensual / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def costo_de_ruta(ruta: Ruta, costos_por_etapa: Mapping[str, Decimal | None]) -> Decimal | None:
    """Suma el costo por bolsa de las etapas. Si falta alguno, devuelve None (pendiente)."""
    total = Decimal(0)
    for etapa in ruta.etapas:
        costo = costos_por_etapa.get(etapa.nombre)
        if costo is None:
            return None
        total += costo
    return total


def costo_de_variante(
    sufijo: str,
    *,
    costo_manijas: Decimal | None,
    costo_impresion: Decimal | None,
) -> Decimal | None:
    if len(sufijo) != 3 or sufijo[0] not in "CS" or sufijo[1] != "M" or sufijo[2] not in "LI":
        raise ValueError(f"sufijo de variante inválido: {sufijo!r}")
    total = CERO
    if sufijo[0] == "C":
        if costo_manijas is None:
            return None
        total += costo_manijas
    if sufijo[2] == "I":
        if costo_impresion is None:
            return None
        total += costo_impresion
    return total
