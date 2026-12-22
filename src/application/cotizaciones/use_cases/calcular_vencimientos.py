# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/calcular_vencimientos.py
"""Caso de uso para calcular desplazamientos y vencimientos de retención."""

from __future__ import annotations

from src.application.cotizaciones.dtos.retencion import (
    CalcularVencimientosRequest,
    CalcularVencimientosResponse,
)
from src.domain.cotizaciones.services import sumar_meses, vencimientos


class CalcularVencimientosUseCase:
    """Calcula fechas de corte y vencimientos de datos/IP en UTC."""

    def execute(self, request: CalcularVencimientosRequest) -> CalcularVencimientosResponse:
        desplazada = sumar_meses(request.momento, request.meses_desplazamiento)
        if request.plazo_meses is None:
            return CalcularVencimientosResponse(fecha_desplazada=desplazada)
        v_datos, v_ip = vencimientos(request.momento, request.plazo_meses)
        return CalcularVencimientosResponse(
            fecha_desplazada=desplazada,
            vencimiento_datos=v_datos,
            vencimiento_ip=v_ip,
        )
