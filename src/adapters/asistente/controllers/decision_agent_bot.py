# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/controllers/decision_agent_bot.py
"""Decisión del Agent Bot por evento: motivo, log por decisión y contadores (T8a/T8c).

El log no lleva contenido de mensajes ni datos personales: solo metadatos del evento y el id de la
conversación de Chatwoot (correlación).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from src.adapters.asistente.controllers.metricas import ContadoresController

log = logging.getLogger("asistente.agent_bot")

# Chatwoot 4.20.1 manda el sender de Message#webhook_data: el usuario trae type «user», el bot
# «agent_bot» y el contacto NO trae type (ese campo solo está en push_event_data).
TIPOS_DEL_EQUIPO = frozenset({"user", "agent_bot"})


def tipo_sender(evento: dict[str, Any]) -> str:
    return str((evento.get("sender") or {}).get("type") or "")


@dataclass(frozen=True)
class DecisionController:
    """Qué hizo el bot con un evento y por qué. Lo lee `_registrar` (log) y los contadores."""

    respondio: bool
    motivo: str


def motivo_sin_datos(evento: dict[str, Any]) -> str:
    if evento.get("event") != "message_created":
        return "ignorado_evento"
    if evento.get("message_type") != "incoming":
        return "ignorado_outgoing"
    if tipo_sender(evento) in TIPOS_DEL_EQUIPO:
        return "ignorado_remitente_equipo"
    return "sin_texto"


def registrar_decision(
    evento: dict[str, Any], decision: DecisionController, contadores: ContadoresController | None
) -> None:
    """Una línea de info por decisión y el conteo. Sin contenido de mensajes ni datos personales:
    solo metadatos del evento y el id de la conversación de Chatwoot (correlación)."""
    if contadores is not None:
        contadores.registrar(decision.respondio, decision.motivo)
    log.info(
        "agent bot: decision respondio=%s motivo=%s evento=%s message_type=%s sender_type=%s "
        "status=%s conversacion=%s",
        decision.respondio,
        decision.motivo,
        evento.get("event") or "-",
        evento.get("message_type") or "-",
        tipo_sender(evento) or "-",
        (evento.get("conversation") or {}).get("status") or "-",
        (evento.get("conversation") or {}).get("id") or "-",
    )
