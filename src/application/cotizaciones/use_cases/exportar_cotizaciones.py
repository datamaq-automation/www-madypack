# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/exportar_cotizaciones.py
"""Caso de uso para construir el resumen diario agregado de cotizaciones."""

from __future__ import annotations

from datetime import datetime

from src.application.cotizaciones.dtos.exportar_cotizaciones import (
    ExportarCotizacionesRequest,
    ExportarCotizacionesResponse,
)
from src.domain.cotizaciones.entities import Seguimiento
from src.domain.cotizaciones.services import (
    canal_de,
    construir_export,
    dia_de_ayer,
    dia_de_negocio,
)


class ExportarCotizacionesUseCase:
    """Agrega métricas diarias de cotizaciones sin datos personales."""

    def execute(self, request: ExportarCotizacionesRequest) -> ExportarCotizacionesResponse:
        fecha = (
            request.fecha
            if request.fecha is not None
            else (dia_de_ayer(request.ahora) if request.usar_ayer else request.ahora.date())
        )
        del_dia = [
            fila
            for fila in request.creaciones
            if dia_de_negocio(datetime.fromisoformat(fila[0])) == fecha
        ]
        filas = [
            (estado, canal_de(fuente, medio, gclid), valor)
            for _, estado, fuente, medio, gclid, valor, _, _, _ in del_dia
        ]
        seguimiento = [
            Seguimiento(
                comercial,
                datetime.fromisoformat(creada),
                None if primera is None else datetime.fromisoformat(primera),
            )
            for creada, _, _, _, _, _, comercial, primera, _ in del_dia
        ]
        lineas_bolsa = [
            (canal_de(b[1], b[2], b[3]), b[4], b[5], b[6], b[7])
            for b in request.bolsas_crudas
            if dia_de_negocio(datetime.fromisoformat(b[0])) == fecha
        ]
        datos = construir_export(
            fecha,
            filas,
            request.rechazos,
            seguimiento,
            request.ahora,
            request.horas_sin_responder,
            canales_entrada=[fila[8] for fila in del_dia],
            clics_whatsapp=request.clics_whatsapp,
            tipos_de_bolsa=lineas_bolsa,
        )
        return ExportarCotizacionesResponse(fecha=fecha, datos=datos)
