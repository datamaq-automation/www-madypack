# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ciclo de vida del presupuesto. Espeja los estados de Xubio (códigos -3, -2, -7, -4, -5)
y sus transiciones. Un cambio que el ciclo no permite lanza TransicionInvalida."""

from __future__ import annotations

from enum import Enum

from domain.presupuestos.errores import TransicionInvalida


class EstadoPresupuesto(Enum):
    PENDIENTE = -3
    APROBADO = -2
    RECHAZADO = -7
    REMITIDO = -4
    FACTURADO = -5

    @property
    def codigo_xubio(self) -> int:
        return self.value

    def cambiar_a(self, nuevo: EstadoPresupuesto) -> EstadoPresupuesto:
        if nuevo not in _TRANSICIONES[self]:
            raise TransicionInvalida(f"de {self.name} no se pasa a {nuevo.name}")
        return nuevo

    def puede_pasar_a(self, nuevo: EstadoPresupuesto) -> bool:
        return nuevo in _TRANSICIONES[self]


_TRANSICIONES: dict[EstadoPresupuesto, frozenset[EstadoPresupuesto]] = {
    EstadoPresupuesto.PENDIENTE: frozenset(
        {EstadoPresupuesto.APROBADO, EstadoPresupuesto.RECHAZADO}
    ),
    EstadoPresupuesto.APROBADO: frozenset(
        {EstadoPresupuesto.REMITIDO, EstadoPresupuesto.FACTURADO}
    ),
    EstadoPresupuesto.REMITIDO: frozenset({EstadoPresupuesto.FACTURADO}),
    EstadoPresupuesto.RECHAZADO: frozenset(),
    EstadoPresupuesto.FACTURADO: frozenset(),
}
