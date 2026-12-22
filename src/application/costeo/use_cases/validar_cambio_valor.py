# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/use_cases/validar_cambio_valor.py
"""Caso de uso para validar la vigencia de un nuevo valor de lista."""

from __future__ import annotations

from src.application.costeo.dtos.valor_lista import (
    ValidarCambioValorRequest,
    ValidarCambioValorResponse,
)
from src.domain.costeo.services import validar_cambio


class ValidarCambioValorUseCase:
    """Valida que el cambio de valor respete la fecha vigente."""

    def execute(self, request: ValidarCambioValorRequest) -> ValidarCambioValorResponse:
        validar_cambio(request.ultimo, request.desde)
        return ValidarCambioValorResponse(valido=True)
