# SPDX-License-Identifier: AGPL-3.0-or-later
"""FuenteDeGastos: de dónde salen los gastos por cuenta y centro (puerto) y su agregación pura.

Los gastos vienen de asientos (Xubio o archivo de importación): cuenta, centro de costo e importe
con signo. Cada cuenta debe estar mapeada a un grupo. Una cuenta sin mapear FALLA: no se ignora,
porque dejaría un gasto fuera del costo sin avisar.

El adaptador vacío de hoy devuelve cero renglones: todos los grupos quedan pendientes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from domain.costeo.costos_fijos.grupos import CentroDeCosto, GrupoDeCosto


@dataclass(frozen=True, slots=True)
class RenglonDeGasto:
    """Un renglón de asiento: cuenta, centro, y el importe con signo (DEBE suma, HABER resta)."""

    periodo: date
    cuenta_codigo: str
    centro: CentroDeCosto | None
    importe: Decimal  # con signo: DEBE positivo, HABER negativo


class CuentaSinMapear(ValueError):
    """Una cuenta del asiento no está en el mapa cuenta → grupo. Falla en vez de ignorarla."""


class FuenteDeGastos(Protocol):
    def renglones(self, desde: date, hasta: date) -> list[RenglonDeGasto]:
        """Renglones del período (ambos extremos incluidos). Lista vacía si no hay datos."""
        ...


class FuenteDeGastosVacia:
    """Adaptador de hoy: sin conexión a Xubio para gastos. Sin renglones: todo queda pendiente."""

    def renglones(self, desde: date, hasta: date) -> list[RenglonDeGasto]:
        del desde, hasta  # el adaptador vacío no consulta nada
        return []


def promedio_mensual_por_grupo(
    renglones: Iterable[RenglonDeGasto],
    mapa_cuenta_grupo: Mapping[str, GrupoDeCosto],
    meses: int,
) -> dict[GrupoDeCosto, Decimal]:
    """Promedio mensual por grupo. Sin renglones, el grupo no aparece (queda pendiente).

    Cuenta sin mapear: CuentaSinMapear. Los meses deben ser positivos.
    """
    if meses <= 0:
        raise ValueError("los meses del promedio deben ser positivos")
    totales: dict[GrupoDeCosto, Decimal] = {}
    for renglon in renglones:
        grupo = mapa_cuenta_grupo.get(renglon.cuenta_codigo)
        if grupo is None:
            raise CuentaSinMapear(f"la cuenta {renglon.cuenta_codigo} no está mapeada a un grupo")
        totales[grupo] = totales.get(grupo, Decimal(0)) + renglon.importe
    return {grupo: total / Decimal(meses) for grupo, total in totales.items()}
