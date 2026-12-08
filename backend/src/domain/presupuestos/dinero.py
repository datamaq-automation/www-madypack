# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dinero: monto, moneda e IVA explícito. No se mezclan montos con y sin IVA en una operación."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from domain.presupuestos.errores import ErrorDeDominio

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


class MezclaDeIva(ErrorDeDominio):
    """Se intentó operar montos con y sin IVA sin convertirlos antes."""
