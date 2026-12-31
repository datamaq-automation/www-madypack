# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_payload.py
"""Payload real del Agent Bot en Chatwoot 4.20.1 (AgentBotListener#message_created).

El evento sale de `Message#webhook_data`: `message_type` es el enum como texto («incoming») y el
`sender` es `Contact#webhook_data`, que NO trae `type` (ese campo solo está en `push_event_data`).
Antes el filtro exigía `sender.type == "contact"` y descartaba todo mensaje del visitante.
"""

from __future__ import annotations

from typing import Any

from src.adapters.asistente.controllers.estados_bot import EstadosBotMemoriaController
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.domain.asistente.value_objects import PoliticaWhatsApp, Respuesta
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento


class _Turno:
    sigue = False
    pasos: tuple[str, ...] = ()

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

    def tiene_persona(self, _remota: str, _limite: float) -> bool | None:
        return False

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


def _buzon_con_sesion() -> BuzonChatwootMemoriaGateway:
    buzon = BuzonChatwootMemoriaGateway()
    buzon.estado.vincular("sesion-1", "555", "sesion-1")
    return buzon


def test_mensaje_real_del_visitante_recibe_respuesta_sin_politica() -> None:
    motor: Any = _Motor()
    responder: Any = _Responder()
    decision = procesar_evento(
        _payload_webhook_real("quiero cotizar"),
        motor,
        _buzon_con_sesion(),
        responder,
        {"estado_pedido": "Contame qué bolsas necesitás."},
        _Notificador(),
    )
    assert decision.respondio is True
    assert responder.enviados == ["Contame qué bolsas necesitás."]


def test_mensaje_real_del_visitante_recibe_respuesta_con_politica() -> None:
    motor: Any = _Motor()
    responder: Any = _Responder()
    estados = EstadosBotMemoriaController()
    decision = procesar_evento(
        _payload_webhook_real("quiero cotizar"),
        motor,
        _buzon_con_sesion(),
        responder,
        {"estado_pedido": "Contame qué bolsas necesitás."},
        _Notificador(),
        politica=PoliticaWhatsApp(motivos=frozenset(), enlace=lambda _r, _m: ""),
        estados=estados,
    )
    assert decision.respondio is True
    assert responder.enviados == ["Contame qué bolsas necesitás."]


def test_cada_decision_deja_una_linea_con_motivo_y_sin_contenido(caplog: Any) -> None:
    import logging

    caplog.set_level(logging.INFO, logger="asistente.agent_bot")
    responder = _Responder()
    motor: Any = _Motor()
    procesar_evento(
        _payload_webhook_real("mi nombre es Juan, cel 1155550000"),
        motor,
        _buzon_con_sesion(),
        responder,
        {"estado_pedido": "ok"},
        _Notificador(),
    )
    lineas = [r.getMessage() for r in caplog.records if "agent bot: decision" in r.getMessage()]
    assert len(lineas) == 1
    assert "respondio=True motivo=respondio" in lineas[0]
    assert "evento=message_created message_type=incoming sender_type=- status=pending" in lineas[0]
    assert "conversacion=555" in lineas[0]
    assert "Juan" not in lineas[0] and "1155550000" not in lineas[0]


def test_un_saliente_del_bot_queda_registrado_como_ignorado() -> None:
    import logging

    caplog_logger = logging.getLogger("asistente.agent_bot")
    caplog_logger.setLevel(logging.INFO)
    registros: list[str] = []

    class _Captura(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            registros.append(record.getMessage())

    manejador = _Captura()
    caplog_logger.addHandler(manejador)
    try:
        evento = {**_payload_webhook_real("hola"), "message_type": "outgoing"}
        evento["sender"] = {"type": "agent_bot", "id": 6}
        motor: Any = _Motor()
        procesar_evento(evento, motor, _buzon_con_sesion(), _Responder(), {}, _Notificador())
    finally:
        caplog_logger.removeHandler(manejador)
    assert any("respondio=False motivo=ignorado_outgoing" in r for r in registros)
