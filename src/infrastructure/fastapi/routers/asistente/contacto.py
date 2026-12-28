# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/contacto.py
"""Ruta HTTP para capturar datos de contacto desde MadyBot y registrar el lead."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from src.application.asistente.use_cases.conversar import Turno
from src.application.asistente.use_cases.registrar_lead import RegistrarLeadAsistenteUseCase
from src.domain.asistente.ports import CanalChatwootGateway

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


def _espejar_contacto_chatwoot(
    chatwoot: CanalChatwootGateway | None,
    textos: Mapping[str, str],
    sesion_id: str,
    datos: ContactoAsistente,
    turno: Turno,
    cotizacion_id: int | None,
    resumen_pedido: str,
) -> None:
    if chatwoot is None:
        return
    atributos: dict[str, object] = {
        "canal_entrada": "asistente",
        "empresa": datos.empresa,
        "pedido": resumen_pedido,
    }
    if cotizacion_id is not None:
        atributos["cotizacion_id"] = cotizacion_id
    chatwoot.actualizar_contacto(
        sesion_id,
        nombre=datos.nombre,
        email=datos.email,
        celular=datos.celular,
        atributos=atributos,
    )
    chatwoot.enviar_mensaje(
        sesion_id,
        f"Lead registrado (#{cotizacion_id or '-'}): {resumen_pedido}",
        tipo="incoming",
    )
    texto_bot = textos.get(turno.respuesta.clave, "").replace("{dato}", turno.respuesta.dato or "")
    if texto_bot:
        chatwoot.enviar_mensaje(sesion_id, texto_bot, tipo="outgoing")


def registrar_ruta_contacto(
    router: APIRouter,
    registrar_lead: RegistrarLeadAsistenteUseCase,
    extraer_ip: Callable[[Request], str],
    responder_json: Callable[[Turno, Mapping[str, str]], JSONResponse],
    textos: Mapping[str, str],
    chatwoot: CanalChatwootGateway | None = None,
) -> None:
    @router.post("/conversaciones/{id_}/contacto")
    def contacto(id_: str, request: Request, datos: ContactoAsistente) -> JSONResponse:
        resultado = registrar_lead.execute(id_, datos.model_dump(), extraer_ip(request))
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
        _espejar_contacto_chatwoot(
            chatwoot,
            textos,
            id_,
            datos,
            resultado.turno,
            resultado.cotizacion_id,
            resultado.resumen_pedido,
        )
        return responder_json(resultado.turno, textos)
