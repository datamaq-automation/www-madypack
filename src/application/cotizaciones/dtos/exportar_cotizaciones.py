# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/dtos/exportar_cotizaciones.py
"""DTOs para exportación diaria agregada de cotizaciones."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

CreacionFila = tuple[str, str, str, str, str, Decimal | None, str, str | None, str]
BolsaCruda = tuple[str, str, str, str, str, str, str, int]


class ExportarCotizacionesRequest(BaseModel):
    ahora: datetime
    fecha: date | None = None
    usar_ayer: bool = False
    horas_sin_responder: int = 24
    creaciones: tuple[CreacionFila, ...] = ()
    bolsas_crudas: tuple[BolsaCruda, ...] = ()
    rechazos: dict[str, int] = {}
    clics_whatsapp: dict[str, int] = {}


class ExportarCotizacionesResponse(BaseModel):
    fecha: date
    datos: dict[str, object]
