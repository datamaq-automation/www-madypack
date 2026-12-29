# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/modo_chatwoot.py
"""Modo Chatwoot del asistente (T6a): con bandeja, el sitio no responde por su cuenta."""

from __future__ import annotations

import logging

from fastapi.responses import JSONResponse
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.ports import CanalChatwootGateway

log = logging.getLogger("asistente")


def mensaje_chatwoot(
    conversar: Conversar, chatwoot: CanalChatwootGateway, id_: str, texto: str
) -> JSONResponse:
    """Modo Chatwoot: el mensaje va solo a la bandeja (incoming). MadyBot no responde."""
    if conversar.estado_actual(id_) is None:
        log.warning("asistente sesion no encontrada sesion=%s", id_[:8])
        return JSONResponse({"ok": False}, status_code=404)
    if not chatwoot.enviar_mensaje(id_, texto, tipo="incoming"):
        return sin_entrega(id_)
    remota = chatwoot.estado.remota_de(id_) or "-"
    log.info("asistente chatwoot mensaje sesion=%s conversacion=%s", id_[:8], remota)
    return respuesta_sin_bot(id_)


def sin_entrega(id_: str) -> JSONResponse:
    """El mensaje no llegó a la bandeja: el widget muestra el error y el visitante puede repetir."""
    log.warning("asistente chatwoot sin entrega sesion=%s", id_[:8])
    return JSONResponse({"ok": False}, status_code=502)


def respuesta_sin_bot(id_: str, texto: str = "") -> JSONResponse:
    """Modo Chatwoot: el operador responde por polling o WS. Sin opciones del bot, y sin texto salvo
    la bienvenida al abrir: se ve en el widget y no se manda a la bandeja."""
    return JSONResponse(
        {
            "ok": True,
            "id": id_,
            "estado": "chatwoot",
            "respuesta": {"clave": "", "opciones": [], "dato": None, "texto": texto},
        }
    )
