# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/dtos/no_entendidos.py
"""DTOs para agrupación de consultas no entendidas del asistente."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GrupoNoEntendidosResponse(BaseModel):
    """Clúster de consultas enmascaradas similares con su frecuencia total."""

    representante: str
    total: int
    variantes: tuple[tuple[str, int], ...]


class ResumirNoEntendidosRequest(BaseModel):
    textos: tuple[str, ...]
    metodo: str = "greedy"
    umbral: float = Field(default=0.45, ge=0.0, le=1.0)
    k: int = Field(default=5, ge=1)


class ResumirNoEntendidosResponse(BaseModel):
    grupos: tuple[GrupoNoEntendidosResponse, ...]
