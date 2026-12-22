# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/use_cases/previsualizar_logo.py
"""Caso de uso para generar vista previa flexográfica de un logo en memoria."""

from __future__ import annotations

import base64

from src.application.asistente.dtos.logo import (
    PrevisualizarLogoRequest,
    PrevisualizarLogoResponse,
)
from src.domain.asistente.ports import ImagenFlexoGateway
from src.domain.asistente.services.imagenes import simular_flexografia
from src.domain.asistente.value_objects import ConfigFlexografia


class PrevisualizarLogoUseCase:
    """Procesa un logo en memoria con simulación flexográfica sin persistir archivos."""

    def __init__(self, gateway: ImagenFlexoGateway, config: ConfigFlexografia) -> None:
        self._gateway = gateway
        self._config = config
        self._mapa_tintas = {t.id: t.rgb for t in config.tintas}

    def execute(self, request: PrevisualizarLogoRequest) -> PrevisualizarLogoResponse:
        if request.lpi not in self._config.lpi_presets:
            raise ValueError(f"LPI no permitido: {request.lpi}")
        if request.papel not in self._config.sustratos:
            raise ValueError(f"Sustrato desconocido: {request.papel}")
        if len(request.tintas) < request.colores:
            raise ValueError("Faltan tintas seleccionadas")
        tintas_rgb = tuple(self._resolver_tinta(tid) for tid in request.tintas[: request.colores])
        angulos = self._config.angulos_por_colores[request.colores]
        rgba = self._gateway.decodificar(request.datos)
        procesada, metricas = simular_flexografia(
            rgba,
            colores=request.colores,
            lpi=request.lpi,
            angulos=angulos,
            tintas_rgb=tintas_rgb,
            sustrato_rgb=self._config.sustratos[request.papel],
        )
        png_bytes = self._gateway.codificar_png(procesada)
        return PrevisualizarLogoResponse(
            png_base64=base64.b64encode(png_bytes).decode("ascii"),
            ancho=procesada.ancho,
            alto=procesada.alto,
            cobertura_tinta_pct=metricas.cobertura_tinta_pct,
            area_tinta_px=metricas.area_tinta_px,
            perimetro_bordes_px=metricas.perimetro_bordes_px,
        )

    def _resolver_tinta(self, tinta_id: str) -> tuple[int, int, int]:
        if tinta_id not in self._mapa_tintas:
            raise ValueError(f"Tinta desconocida: {tinta_id}")
        return self._mapa_tintas[tinta_id]
