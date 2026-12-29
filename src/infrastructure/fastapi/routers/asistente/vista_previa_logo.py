# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/vista_previa_logo.py
"""Rutas en memoria para vista previa flexográfica de logos en MadyBot."""

from __future__ import annotations

from functools import partial
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse
from src.adapters.asistente.gateways.imagen_flexo import ImagenInvalidaError
from src.application.asistente.dtos.logo import PrevisualizarLogoRequest
from src.application.asistente.use_cases.previsualizar_logo import PrevisualizarLogoUseCase
from src.domain.asistente.value_objects import ConfigFlexografia
from src.infrastructure.fastapi.dependencies.trabajos import MAXIMO_CALCULO, TrabajosEnHilos


def registrar_rutas_vista_previa_logo(
    router: APIRouter,
    caso_logo: PrevisualizarLogoUseCase,
    config_flexo: ConfigFlexografia,
) -> None:
    """Registra GET /api/asistente/flexografia y POST /api/asistente/vista-previa-logo."""
    hilos = TrabajosEnHilos(MAXIMO_CALCULO)

    @router.get("/flexografia")
    def presets_flexografia() -> dict[str, object]:
        return {
            "habilitada": True,
            "lpi_presets": list(config_flexo.lpi_presets),
            "lpi_defecto": config_flexo.lpi_defecto,
            "tintas": [
                {"id": t.id, "nombre": t.nombre, "rgb": list(t.rgb)} for t in config_flexo.tintas
            ],
            "sustratos": list(config_flexo.sustratos),
        }

    @router.post("/vista-previa-logo")
    async def previsualizar_logo(
        archivo: Annotated[UploadFile, File()],
        colores: Annotated[int, Form()] = 1,
        lpi: Annotated[int, Form()] = config_flexo.lpi_defecto,
        tintas: Annotated[str, Form()] = "negro",
        papel: Annotated[str, Form()] = "Kraft marrón",
    ) -> JSONResponse:
        datos = await archivo.read()
        lista_tintas = tuple(t.strip() for t in tintas.split(",") if t.strip())
        try:
            pedido = PrevisualizarLogoRequest(
                datos=datos, colores=colores, lpi=lpi, tintas=lista_tintas, papel=papel
            )
            res = await hilos.ejecutar(partial(caso_logo.execute, pedido))
        except (ImagenInvalidaError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=422)
        return JSONResponse({"ok": True, **res.model_dump()})
