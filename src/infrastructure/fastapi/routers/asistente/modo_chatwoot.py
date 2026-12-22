# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/modo_chatwoot.py
"""Modo Chatwoot del asistente (T6a): con bandeja, el sitio no responde por su cuenta."""

from __future__ import annotations

import logging

from fastapi.responses import JSONResponse
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.ports import CanalChatwootGateway

log = logging.getLogger("asistente")


def inicio_chatwoot(chatwoot: CanalChatwootGateway, id_: str) -> JSONResponse:
    """Modo Chatwoot: el sitio no responde por su cuenta; atiende un operador."""
    remota = chatwoot.iniciar_conversacion(id_)
    log.info("asistente chatwoot inicio sesion=%s conversacion=%s", id_[:8], remota or "-")
    return respuesta_sin_bot(id_)


def mensaje_chatwoot(
    conversar: Conversar, chatwoot: CanalChatwootGateway, id_: str, texto: str
) -> JSONResponse:
    """Modo Chatwoot: el mensaje va solo a la bandeja (incoming). MadyBot no responde."""
    if conversar.estado_actual(id_) is None:
        log.warning("asistente sesion no encontrada sesion=%s", id_[:8])
        return JSONResponse({"ok": False}, status_code=404)
    chatwoot.enviar_mensaje(id_, texto, tipo="incoming")
    remota = chatwoot.estado.remota_de(id_) or "-"
    log.info("asistente chatwoot mensaje sesion=%s conversacion=%s", id_[:8], remota)
    return respuesta_sin_bot(id_)


def respuesta_sin_bot(id_: str) -> JSONResponse:
    """Modo Chatwoot: sin texto ni opciones del bot. El operador responde por polling o WS."""
    return JSONResponse(
        {
            "ok": True,
            "id": id_,
            "estado": "chatwoot",
            "respuesta": {"clave": "", "opciones": [], "dato": None, "texto": ""},
        }
    )
