# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/precios/sin_precios.py
"""Fuente de precios por defecto: no conoce ningún precio.

Con esta fuente el valor de cada cotización queda null y el envío no cambia.
"""

from __future__ import annotations

from decimal import Decimal

from src.domain.compartido.value_objects import Cantidad, Combinacion


class SinPreciosGateway:
    origen = "sin-precios"

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        return None
