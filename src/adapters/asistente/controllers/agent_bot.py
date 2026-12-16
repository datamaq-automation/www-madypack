# SPDX-License-Identifier: AGPL-3.0-or-later
"""Endpoint del Agent Bot «MadyBot» en Chatwoot (T6b).

Chatwoot manda aquí los eventos message_created de la bandeja. Solo atendemos los mensajes del
visitante (message_type incoming, sender contact): los outgoing y los del propio bot se ignoran,
así no hay bucles. La respuesta del motor sale por la Application API con el token del bot.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from adapters.asistente.gateways.chatwoot_http import verificar_firma_agent_bot
from application.asistente.gateways.chatwoot import CanalChatwoot, ResponderAgentBot
from application.asistente.use_cases.conversar import Conversar, Turno

log = logging.getLogger("asistente.agent_bot")


class _NotificadorLike(Protocol):
    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None: ...


def _texto_del_turno(turno: Turno, textos: dict[str, str]) -> str:
    r = turno.respuesta
    return textos.get(r.clave, "").replace("{dato}", r.dato or "")


# Clave del motor → motivo de la lista configurable (ASISTENTE_MOTIVOS_WHATSAPP).
MOTIVO_POR_CLAVE = {
    "derivar_pedido_del_cliente": "pedido_cliente",
    "derivar_fuera_de_catalogo": "fuera_de_catalogo",
    "derivar_sin_precio": "sin_precio",
    "derivar_no_entiende": "no_entiende",
    "precio": "precio_con_datos",
}


@dataclass(frozen=True)
class PoliticaWhatsApp:
    """Qué motivos dan el enlace de WhatsApp de ventas, y cómo se arma el enlace (ref → URL)."""

    motivos: frozenset[str]
    enlace: Callable[[str], str]


def _es_mensaje_del_visitante(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "incoming"
        and (evento.get("sender") or {}).get("type") == "contact"
    )


def _atendible(estado: str | None) -> bool:
    # Derivada: el bot ya no responde en esta conversación; la atiende la bandeja.
    return estado is not None and estado != "derivada"


def procesar_evento(
    evento: dict[str, Any],
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
) -> bool:
    """Atiende un evento. Devuelve True si el bot respondió."""
    if not _es_mensaje_del_visitante(evento):
        return False
    remota_id = str((evento.get("conversation") or {}).get("id", ""))
    contenido = str(evento.get("content") or "").strip()
    if not remota_id or not contenido:
        return False
    sesion = chatwoot.remota_a_sesion.get(remota_id)
    if sesion is None or not _atendible(conversar.estado_actual(sesion)):
        return False
    turno = conversar.mensaje(sesion, contenido)
    if turno is None:
        return False
    texto = _texto_del_turno(turno, textos)
    mensaje_id = responder.responder(remota_id, texto)
    if mensaje_id is None:
        return False
    chatwoot.registrar_mensaje_operador(remota_id, texto, mensaje_id=mensaje_id)
    notificador.notificar(sesion, {"id": mensaje_id, "texto": texto})
    return True


def registrar_ruta_agent_bot(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    *,
    ahora: Callable[[], float] = time.time,
) -> None:
    """Cerrado por defecto: sin CHATWOOT_AGENT_BOT_SECRET la ruta no se monta."""
    if not secreto:
        log.error("agent bot sin CHATWOOT_AGENT_BOT_SECRET: /api/asistente/agent-bot no se monta")
        return

    @router.post("/agent-bot")
    async def agent_bot(request: Request) -> JSONResponse:
        cuerpo = await request.body()
        firma_ok = verificar_firma_agent_bot(
            cuerpo,
            request.headers.get("x-chatwoot-timestamp", ""),
            request.headers.get("x-chatwoot-signature", ""),
            secreto,
            int(ahora()),
        )
        if not firma_ok:
            log.warning("agent bot: firma invalida o fuera de ventana")
            return JSONResponse({"ok": False}, status_code=401)
        try:
            evento = json.loads(cuerpo.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JSONResponse({"ok": False}, status_code=400)
        respondio = procesar_evento(evento, conversar, chatwoot, responder, textos, notificador)
        return JSONResponse({"ok": True, "respondio": respondio})


def registrar_agent_bot_si_hay(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwoot | None,
    responder: ResponderAgentBot | None,
    textos: dict[str, str],
    notificador: _NotificadorLike,
) -> None:
    """Sin bandeja o sin agente configurado, no hay endpoint del bot."""
    if chatwoot is None or responder is None:
        return
    registrar_ruta_agent_bot(router, secreto, conversar, chatwoot, responder, textos, notificador)
