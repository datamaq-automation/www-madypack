# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/dtos/logo.py
"""DTOs para vista previa flexográfica de logos en memoria."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PrevisualizarLogoRequest(BaseModel):
    datos: bytes = Field(min_length=1)
    colores: int = Field(default=1, ge=1, le=2)
    lpi: int = Field(default=65, gt=0)
    tintas: tuple[str, ...] = ("negro",)
    papel: str = "Kraft marrón"


class PrevisualizarLogoResponse(BaseModel):
    png_base64: str
    ancho: int
    alto: int
    cobertura_tinta_pct: float
    area_tinta_px: int
    perimetro_bordes_px: int
