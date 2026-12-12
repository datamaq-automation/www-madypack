# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios del costeo: papel, pegamento, mano de obra, sistemas de costo, rutas y vigencias."""

from __future__ import annotations

from decimal import Decimal

from domain.costeo.value_objects import (
    CERO,
)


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
