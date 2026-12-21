# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/presupuestos/value_objects.py
"""Objetos de valor del presupuesto: dinero, estado del presupuesto y vigencia."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from src.domain.presupuestos.exceptions import (
    MezclaDeIva,
    TransicionInvalida,
)

_CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Dinero:
    """Monto en una moneda. `con_iva` dice si incluye IVA: es explícito, nunca implícito."""

    monto: Decimal
    con_iva: bool
    moneda: str = "ARS"

    def __post_init__(self) -> None:
        if self.moneda != "ARS":
            raise ValueError(f"moneda no soportada: {self.moneda!r}")
        if self.monto < 0:
            raise ValueError(f"el monto no puede ser negativo: {self.monto}")

    def __add__(self, otro: Dinero) -> Dinero:
        self._exigir_compatible(otro)
        return Dinero(self.monto + otro.monto, con_iva=self.con_iva, moneda=self.moneda)

    def por_cantidad(self, unidades: int) -> Dinero:
        if unidades < 0:
            raise ValueError(f"la cantidad no puede ser negativa: {unidades}")
        return Dinero(self.monto * unidades, con_iva=self.con_iva, moneda=self.moneda)

    def sin_iva(self, alicuota: Decimal) -> Dinero:
        """Neto de IVA. Si el monto ya es neto, se devuelve igual."""
        if not self.con_iva:
            return self
        neto = (self.monto / (1 + alicuota)).quantize(_CENTAVO, rounding=ROUND_HALF_UP)
        return Dinero(neto, con_iva=False, moneda=self.moneda)

    def con_iva_incluido(self, alicuota: Decimal) -> Dinero:
        """Con IVA incluido. Si el monto ya incluye IVA, se devuelve igual."""
        if self.con_iva:
            return self
        bruto = (self.monto * (1 + alicuota)).quantize(_CENTAVO, rounding=ROUND_HALF_UP)
        return Dinero(bruto, con_iva=True, moneda=self.moneda)

    def _exigir_compatible(self, otro: Dinero) -> None:
        if self.con_iva != otro.con_iva:
            raise MezclaDeIva("no se suman montos con IVA y sin IVA")
        if self.moneda != otro.moneda:
            raise ValueError("no se suman montos de distinta moneda")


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


@dataclass(frozen=True, slots=True)
class Vigencia:
    emitido: date
    vence: date

    def __post_init__(self) -> None:
        if self.vence < self.emitido:
            raise ValueError("el vencimiento no puede ser anterior a la emisión")

    def vigente_en(self, dia: date) -> bool:
        return self.emitido <= dia <= self.vence
