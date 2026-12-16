# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ruta HTTP para capturar datos de contacto desde MadyBot y registrar el lead."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from application.asistente.use_cases.conversar import Turno
from application.asistente.use_cases.registrar_lead import RegistrarLeadAsistente

log = logging.getLogger("asistente.api")


class ContactoAsistente(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=160)
    celular: str = Field(min_length=6, max_length=40)
    empresa: str = Field(default="", max_length=120)
    novedades: str = Field(default="", max_length=10)
    utm_source: str = Field(default="", max_length=100)
    utm_medium: str = Field(default="", max_length=100)
    utm_campaign: str = Field(default="", max_length=100)
    utm_term: str = Field(default="", max_length=100)
    utm_content: str = Field(default="", max_length=100)
    gclid: str = Field(default="", max_length=120)


def registrar_ruta_contacto(
    router: APIRouter,
    registrar_lead: RegistrarLeadAsistente,
    extraer_ip: Callable[[Request], str],
    responder_json: Callable[[Turno, Mapping[str, str]], JSONResponse],
    textos: Mapping[str, str],
) -> None:
    @router.post("/conversaciones/{id_}/contacto")
    def contacto(id_: str, request: Request, datos: ContactoAsistente) -> JSONResponse:
        resultado = registrar_lead.ejecutar(id_, datos.model_dump(), extraer_ip(request))
        if resultado.estado_http != 200 or resultado.turno is None:
            log.warning(
                "asistente contacto rechazado sesion=%s codigo=%s",
                id_[:8],
                resultado.estado_http,
            )
            return JSONResponse(
                {"ok": False, "errores": list(resultado.errores)},
                status_code=resultado.estado_http,
            )
        log.info(
            "asistente lead registrado sesion=%s cotizacion_id=%s estado=%s",
            id_[:8],
            resultado.cotizacion_id,
            resultado.turno.estado,
        )
        return responder_json(resultado.turno, textos)
