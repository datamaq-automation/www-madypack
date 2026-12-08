# SPDX-License-Identifier: AGPL-3.0-or-later
"""Desglose de IVA de un monto neto (decisión del dueño, 29/11/2026; ver docs/gestion).

Los precios internos son NETOS (sin IVA, decisión del 20/11). La alícuota es un parámetro, no un
literal: si falta, el IVA y el total quedan None (pendiente), sin inventar. El IVA se redondea a
centavos y se aplica al final, sobre el neto.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DesgloseIva:
    """Neto, alícuota, IVA y total como campos separados. None = dato pendiente."""

    neto: Decimal | None
    alicuota: Decimal | None
    iva: Decimal | None
    total: Decimal | None

    @classmethod
    def desde_neto(cls, neto: Decimal | None, alicuota: Decimal | None) -> DesgloseIva:
        if neto is None:
            return cls(neto=None, alicuota=alicuota, iva=None, total=None)
        if neto < 0:
            raise ValueError("el neto no puede ser negativo")
        if alicuota is None:
            return cls(neto=neto, alicuota=None, iva=None, total=None)
        if alicuota < 0:
            raise ValueError("la alícuota no puede ser negativa")
        iva = (neto * alicuota).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        return cls(neto=neto, alicuota=alicuota, iva=iva, total=neto + iva)
