# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entidades del costeo: objetos vacíos sin datos (nulos) para fuentes sin registros."""

from __future__ import annotations

from datetime import date
from decimal import Decimal


class FuenteDeGastosFinancierosVacia:
    """Adaptador de hoy: sin fuente conectada. Siempre pendiente; nunca un cero."""

    def importe_mensual(self, desde: date, hasta: date) -> Decimal | None:
        del desde, hasta  # el adaptador vacío no consulta nada
        return None
