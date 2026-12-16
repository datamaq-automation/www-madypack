# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agent Bot «MadyBot» de Chatwoot (T6b): enlace de WhatsApp, etiquetas y firma del endpoint."""

from __future__ import annotations

from typing import Any

from adapters.asistente.controllers.agent_bot import (
    ETIQUETA_WHATSAPP,
    AgenteBot,
    PoliticaWhatsApp,
)
from application.asistente.gateways.chatwoot import BuzonChatwootEnMemoria
from domain.asistente.value_objects import Respuesta

SECRETO = "secreto-del-agent-bot-de-prueba"
ENLACE = "https://api.whatsapp.com/send/?ref=prueba"
MOTIVOS = frozenset(
    {"precio_con_datos", "fuera_de_catalogo", "sin_precio", "no_entiende", "pedido_cliente"}
)
TEXTOS = {"derivar_fuera_de_catalogo": "Te derivo.", "derivar_bajo_el_minimo": "Al proveedor."}


class _Turno:
    def __init__(self, id: str, clave: str, estado: str) -> None:
        self.id, self.respuesta, self.estado = id, Respuesta(clave), estado


class _Motor:
    """Conversar de guion: cada mensaje devuelve el siguiente turno preparado."""

    def __init__(self, turnos: list[_Turno]) -> None:
        self.turnos, self.iniciados = list(turnos), 0

    def iniciar(self) -> _Turno:
        self.iniciados += 1
        return _Turno(f"nueva-{self.iniciados}", "bienvenida", "saludo")

    def mensaje(self, _id: str, _texto: str) -> _Turno:
        return self.turnos.pop(0)


class _Responder:
    def __init__(self) -> None:
        self.enviados: list[tuple[str, str]] = []
        self.etiquetas: list[tuple[str, str]] = []

    def responder(self, remota: str, contenido: str) -> str | None:
        self.enviados.append((remota, contenido))
        return f"msg-{len(self.enviados)}"

    def etiquetar(self, remota: str, etiqueta: str) -> None:
        self.etiquetas.append((remota, etiqueta))


class _Notificador:
    def notificar(self, _sesion: str, _payload: dict[str, str]) -> None:
        pass


def _agente(motor: Any, responder: _Responder, motivos: frozenset[str] = MOTIVOS) -> AgenteBot:
    politica = PoliticaWhatsApp(motivos=motivos, enlace=lambda _ref: ENLACE)
    buzon = BuzonChatwootEnMemoria()
    buzon.iniciar_conversacion("sesion-1")
    return AgenteBot(motor, buzon, responder, dict(TEXTOS), _Notificador(), politica)


def _visitante(texto: str = "hola", **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "event": "message_created",
        "message_type": "incoming",
        "content": texto,
        "sender": {"type": "contact", "id": 7},
        "conversation": {"id": "cw-1"},
    }
    base.update(cambios)
    return base


def test_derivacion_con_motivo_de_whatsapp_manda_enlace_y_etiqueta() -> None:
    responder = _Responder()
    motor = _Motor([_Turno("s", "derivar_fuera_de_catalogo", "derivada")])
    assert _agente(motor, responder).atender(_visitante()) is True
    assert responder.enviados[0][1] == f"Te derivo.\n{ENLACE}"
    assert responder.etiquetas == [("cw-1", ETIQUETA_WHATSAPP)]


def test_derivacion_al_proveedor_o_motivo_fuera_de_la_lista_no_da_enlace() -> None:
    responder = _Responder()
    motor = _Motor(
        [
            _Turno("s", "derivar_bajo_el_minimo", "derivada"),
            _Turno("s", "derivar_fuera_de_catalogo", "derivada"),
        ]
    )
    agente = _agente(motor, responder, motivos=frozenset({"sin_precio"}))
    agente.atender(_visitante())
    agente.atender(_visitante())
    assert [c for _, c in responder.enviados] == ["Al proveedor.", "Te derivo."]
    assert responder.etiquetas == []


def test_tras_whatsapp_el_bot_repite_el_enlace_sin_pedir_datos() -> None:
    responder = _Responder()
    motor = _Motor(
        [
            _Turno("s", "derivar_fuera_de_catalogo", "derivada"),
            _Turno("nueva-1", "estado_contacto", "contacto"),
        ]
    )
    agente = _agente(motor, responder)
    agente.atender(_visitante())
    assert agente.atender(_visitante("quiero el precio otra vez")) is True
    assert motor.iniciados == 1  # conversación nueva, sin saludo
    assert responder.enviados[1][1] == ENLACE  # sin pedir nombre, email ni celular


def _politica() -> PoliticaWhatsApp:
    return PoliticaWhatsApp(motivos=MOTIVOS, enlace=lambda _ref: ENLACE)
