# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gastos financieros: elemento de costo propio, fuera del costo de producto (decisión del dueño,
07/12/2026).

El importe mensual sale de una fuente detrás de un puerto (hoy vacía: sin dato, queda pendiente).
Nunca se inventa un número: sin importe, el renglón es None y el total del precio queda pendiente.
Los códigos de cuenta y los valores reales son confidenciales: no van al repo.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

CENTAVO = Decimal("0.01")


class FuenteDeGastosFinancieros(Protocol):
    def importe_mensual(self, desde: date, hasta: date) -> Decimal | None:
        """Promedio mensual de gastos financieros del período. None = pendiente (sin dato)."""
        ...


class FuenteDeGastosFinancierosVacia:
    """Adaptador de hoy: sin fuente conectada. Siempre pendiente; nunca un cero."""

    def importe_mensual(self, desde: date, hasta: date) -> Decimal | None:
        del desde, hasta  # el adaptador vacío no consulta nada
        return None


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
