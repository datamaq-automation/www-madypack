# SPDX-License-Identifier: AGPL-3.0-or-later
"""Payload real del Agent Bot en Chatwoot 4.20.1 (AgentBotListener#message_created).

El evento sale de `Message#webhook_data`: `message_type` es el enum como texto («incoming») y el
`sender` es `Contact#webhook_data`, que NO trae `type` (ese campo solo está en `push_event_data`).
Antes el filtro exigía `sender.type == "contact"` y descartaba todo mensaje del visitante.
"""

from __future__ import annotations

from typing import Any

from adapters.asistente.controllers.agent_bot import EstadoBot, PoliticaWhatsApp, procesar_evento
from application.asistente.gateways.chatwoot import BuzonChatwootEnMemoria
from domain.asistente.value_objects import Respuesta


class _Turno:
    def __init__(self, clave: str, estado: str) -> None:
        self.id, self.respuesta, self.estado = "m", Respuesta(clave), estado


class _Motor:
    def __init__(self) -> None:
        self.iniciados = 0

    def iniciar(self) -> _Turno:
        self.iniciados += 1
        return _Turno("bienvenida", "saludo")

    def mensaje(self, _id: str, _texto: str) -> _Turno:
        return _Turno("estado_pedido", "pedido")

    def estado_actual(self, _id: str) -> str:
        return "pedido"


class _Responder:
    def __init__(self) -> None:
        self.enviados: list[str] = []

    def responder(self, _remota: str, contenido: str) -> str | None:
        self.enviados.append(contenido)
        return f"msg-{len(self.enviados)}"

    def etiquetar(self, _remota: str, _etiqueta: str) -> None:
        return None

    def leer_etiquetas(self, _remota: str) -> frozenset[str] | None:
        return frozenset()


class _Notificador:
    def notificar(self, _sesion: str, _payload: dict[str, str]) -> None:
        return None


def _payload_webhook_real(texto: str) -> dict[str, Any]:
    """Forma de Message#webhook_data (Chatwoot 4.20.1) para un mensaje entrante de un contacto."""
    return {
        "event": "message_created",
        "id": 901,
        "content": texto,
        "content_type": "text",
        "message_type": "incoming",
        "private": False,
        "source_id": None,
        "created_at": 1765900000,
        "account": {"id": 1, "name": "Madypack"},
        "inbox": {"id": 16, "name": "MadyBot · staging"},
        "conversation": {"id": 555, "display_id": 555, "status": "pending", "labels": []},
        "sender": {
            "id": 7,
            "name": "Visitante",
            "email": None,
            "identifier": None,
            "phone_number": None,
            "thumbnail": "",
            "blocked": False,
            "contact_type": None,
            "additional_attributes": {},
            "custom_attributes": {},
            "account": {"id": 1, "name": "Madypack"},
        },
    }


def _buzon_con_sesion() -> BuzonChatwootEnMemoria:
    buzon = BuzonChatwootEnMemoria()
    buzon.remota_a_sesion["555"] = "sesion-1"
    return buzon


def test_mensaje_real_del_visitante_recibe_respuesta_sin_politica() -> None:
    motor: Any = _Motor()
    responder: Any = _Responder()
    respondio = procesar_evento(
        _payload_webhook_real("quiero cotizar"),
        motor,
        _buzon_con_sesion(),
        responder,
        {"estado_pedido": "Contame qué bolsas necesitás."},
        _Notificador(),
    )
    assert respondio is True
    assert responder.enviados == ["Contame qué bolsas necesitás."]


def test_mensaje_real_del_visitante_recibe_respuesta_con_politica() -> None:
    motor: Any = _Motor()
    responder: Any = _Responder()
    estados: dict[str, EstadoBot] = {}
    respondio = procesar_evento(
        _payload_webhook_real("quiero cotizar"),
        motor,
        _buzon_con_sesion(),
        responder,
        {"estado_pedido": "Contame qué bolsas necesitás."},
        _Notificador(),
        politica=PoliticaWhatsApp(motivos=frozenset(), enlace=lambda _r, _m: ""),
        estados=estados,
    )
    assert respondio is True
    assert responder.enviados == ["Contame qué bolsas necesitás."]
