# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/dtos/valor_lista.py
"""DTOs para validar cambios de valores de lista."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel
from src.domain.costeo.value_objects import ValorVigente


class ValidarCambioValorRequest(BaseModel):
    ultimo: ValorVigente | None
    desde: date


class ValidarCambioValorResponse(BaseModel):
    valido: bool = True
