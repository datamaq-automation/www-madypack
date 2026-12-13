# SPDX-License-Identifier: AGPL-3.0-or-later
"""API del asistente (SPEC 20, §4): crear una conversación y mandarle mensajes. Solo JSON.

    POST /api/asistente/conversaciones                → {ok, id, estado, respuesta}
    POST /api/asistente/conversaciones/{id}/mensajes  → {ok, id, estado, respuesta}

`respuesta` es {clave, opciones, dato, texto}: claves fijas, nunca el texto del cliente. `texto`
es el aprobado para esa clave (textos.yaml), con «{dato}» reemplazado; vacío si no hay. Las
protecciones (Turnstile, límite por IP) entran como `admitir`, que arma la composición: este
módulo no conoce el resto del sitio.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Mapping
from typing import Annotated

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from application.asistente.use_cases.conversar import Conversar, Turno

LARGO_MAXIMO_MENSAJE = 500
# admitir(request, token) -> None si pasa, o el código HTTP del rechazo (422, 429).
Admitir = Callable[[Request, str], int | None]


class NuevaConversacion(BaseModel):
    token: str = Field(default="", max_length=4096)


# R12: caracteres de control (salvo tab y saltos de línea) y de formato (Cf: override bidi,
# espacios de ancho cero) no llegan a la conversación: el mensaje se rechaza con 422.
_SALTOS_PERMITIDOS = frozenset("\t\n\r")


class Mensaje(BaseModel):
    texto: str = Field(min_length=1, max_length=LARGO_MAXIMO_MENSAJE)

    @field_validator("texto")
    @classmethod
    def _texto_utilizable(cls, texto: str) -> str:
        if not texto.strip():
            raise ValueError("el mensaje no puede ser solo espacios")
        for caracter in texto:
            if caracter in _SALTOS_PERMITIDOS:
                continue
            if unicodedata.category(caracter) in ("Cc", "Cf"):
                raise ValueError("el mensaje tiene caracteres de control")
        return texto


def crear_router_asistente(
    conversar: Conversar, admitir: Admitir, textos: Mapping[str, str] | None = None
) -> APIRouter:
    textos = dict(textos or {})
    router = APIRouter(prefix="/api/asistente")

    @router.post("/conversaciones")
    def nueva(
        request: Request,
        datos: Annotated[NuevaConversacion, Body()] = NuevaConversacion(),  # noqa: B008
    ) -> JSONResponse:
        rechazo = admitir(request, datos.token)
        if rechazo is not None:
            return JSONResponse({"ok": False}, status_code=rechazo)
        return _json(conversar.iniciar(), textos)

    @router.post("/conversaciones/{id_}/mensajes")
    def mensaje(id_: str, datos: Mensaje) -> JSONResponse:
        turno = conversar.mensaje(id_, datos.texto)
        if turno is None:
            return JSONResponse({"ok": False}, status_code=404)
        return _json(turno, textos)

    return router


def _json(turno: Turno, textos: Mapping[str, str]) -> JSONResponse:
    r = turno.respuesta
    texto = textos.get(r.clave, "").replace("{dato}", r.dato or "")
    return JSONResponse(
        {
            "ok": True,
            "id": turno.id,
            "estado": turno.estado,
            "respuesta": {
                "clave": r.clave,
                "opciones": list(r.opciones),
                "dato": r.dato,
                "texto": texto,
            },
        }
    )
