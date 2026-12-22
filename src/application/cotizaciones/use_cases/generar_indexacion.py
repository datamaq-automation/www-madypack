# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/generar_indexacion.py
"""Caso de uso para construir robots.txt, sitemap.xml y llms.txt."""

from __future__ import annotations

from src.application.cotizaciones.dtos.indexacion import (
    GenerarIndexacionRequest,
    GenerarIndexacionResponse,
)
from src.domain.cotizaciones.services import archivo_de_ruta, llms_txt, robots_txt, sitemap_xml


class GenerarIndexacionUseCase:
    """Genera el contenido de los archivos de indexación según `INDEXABLE`."""

    def execute(self, request: GenerarIndexacionRequest) -> GenerarIndexacionResponse:
        robots = robots_txt(request.indexable)
        if not request.indexable:
            return GenerarIndexacionResponse(robots_txt=robots)
        fechas = {
            ruta: request.fechas_por_archivo[archivo_de_ruta(ruta)]
            for ruta in request.rutas
            if archivo_de_ruta(ruta) in request.fechas_por_archivo
        }
        return GenerarIndexacionResponse(
            robots_txt=robots,
            sitemap_xml=sitemap_xml(fechas, request.rutas),
            llms_txt=llms_txt(),
        )
