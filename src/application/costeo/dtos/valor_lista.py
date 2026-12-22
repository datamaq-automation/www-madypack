# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/dtos/valor_lista.py
"""DTOs para validar cambios de valores de lista."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.domain.costeo.value_objects import ValorVigente


@dataclass(frozen=True, slots=True)
class ValidarCambioValorRequest:
    ultimo: ValorVigente | None
    desde: date


@dataclass(frozen=True, slots=True)
class ValidarCambioValorResponse:
    valido: bool = True
