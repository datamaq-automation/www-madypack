# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/remuneraciones/ports.py
"""Puerto de acceso a datos de la remuneración: salarios pagados por categoría y fecha."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Protocol


class SalariosRepository(Protocol):
    """Puerto: el mensual pagado a una categoría en una fecha, con su versión. None si no hay
    dato."""

    def mensual(self, categoria: int, fecha: date) -> tuple[Decimal, str] | None: ...
