# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/dtos/retencion.py
"""DTOs para cálculo de plazos y vencimientos de retención."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CalcularVencimientosRequest(BaseModel):
    momento: datetime
    meses_desplazamiento: int = 0
    plazo_meses: int | None = None


class CalcularVencimientosResponse(BaseModel):
    fecha_desplazada: datetime
    vencimiento_datos: datetime | None = None
    vencimiento_ip: datetime | None = None
