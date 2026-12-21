# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/mappers/confirmacion.py
"""Regla de aplicación: tope diario de confirmaciones al visitante."""

from __future__ import annotations

from datetime import datetime, timedelta

from src.domain.cotizaciones.ports import CotizacionesRepository

LIMITE_CONFIRMACIONES_POR_DIA = 3
VENTANA_CONFIRMACIONES = timedelta(hours=24)


def confirmacion_permitida(repo: CotizacionesRepository, email: str, ahora: datetime) -> bool:
    """True si esa dirección todavía no alcanzó el tope de confirmaciones de las últimas 24 h."""
    recientes = repo.contar_cotizaciones_de(email, ahora - VENTANA_CONFIRMACIONES)
    return recientes <= LIMITE_CONFIRMACIONES_POR_DIA
