# SPDX-License-Identifier: AGPL-3.0-or-later
"""Derivación a WhatsApp de ventas desde el Agent Bot (T6b): enlace y etiqueta."""

from __future__ import annotations

from typing import Any

from adapters.asistente.controllers.agent_bot import (
    ETIQUETA_WHATSAPP,
    EstadoBot,
    PoliticaWhatsApp,
    procesar_evento,
)
from application.asistente.gateways.chatwoot import BuzonChatwootEnMemoria
from domain.asistente.value_objects import Respuesta

ENLACE = "https://api.whatsapp.com/send/?ref=prueba"
MOTIVOS = frozenset({"fuera_de_catalogo", "precio_con_datos", "pedido_cliente"})
TEXTOS = {"derivar_fuera_de_catalogo": "Te derivo.", "derivar_bajo_el_minimo": "Al proveedor."}


class _Turno:
    def __init__(self, clave: str, estado: str) -> None:
        self.id, self.respuesta, self.estado = "m", Respuesta(clave), estado


class _Motor:
    """Conversar de guion: cada mensaje devuelve el siguiente turno preparado."""

    def __init__(self, turnos: list[_Turno]) -> None:
        self.turnos, self.iniciados = list(turnos), 0

    def iniciar(self) -> _Turno:
        self.iniciados += 1
        return _Turno("bienvenida", "saludo")

    def mensaje(self, _id: str, _texto: str) -> _Turno:
        return self.turnos.pop(0)


class _Responder:
    def __init__(self) -> None:
        self.enviados: list[str] = []
        self.etiquetas: list[str] = []

    def responder(self, _remota: str, contenido: str) -> str | None:
        self.enviados.append(contenido)
        return f"msg-{len(self.enviados)}"

    def etiquetar(self, _remota: str, etiqueta: str) -> None:
        self.etiquetas.append(etiqueta)


class _Notificador:
    def notificar(self, _sesion: str, _payload: dict[str, str]) -> None:
        pass


def _visitante(texto: str = "hola") -> dict[str, Any]:
    return {
        "event": "message_created",
        "message_type": "incoming",
        "content": texto,
        "sender": {"type": "contact", "id": 7},
        "conversation": {"id": "cw-1"},
    }


def _entorno(turnos: list[_Turno]) -> tuple[_Motor, BuzonChatwootEnMemoria, _Responder]:
    buzon = BuzonChatwootEnMemoria()
    buzon.iniciar_conversacion("sesion-1")
    return _Motor(turnos), buzon, _Responder()


def _politica() -> PoliticaWhatsApp:
    return PoliticaWhatsApp(motivos=MOTIVOS, enlace=lambda _ref: ENLACE)


def _atender(
    motor: Any,
    buzon: BuzonChatwootEnMemoria,
    responder: _Responder,
    estados: dict[str, EstadoBot],
    texto: str = "hola",
) -> bool:
    return procesar_evento(
        _visitante(texto),
        motor,
        buzon,
        responder,
        dict(TEXTOS),
        _Notificador(),
        politica=_politica(),
        estados=estados,
    )


def test_derivacion_con_motivo_de_whatsapp_manda_enlace_y_etiqueta() -> None:
    motor, buzon, responder = _entorno([_Turno("derivar_fuera_de_catalogo", "derivada")])
    assert _atender(motor, buzon, responder, {}) is True
    assert responder.enviados == [f"Te derivo.\n{ENLACE}"]
    assert responder.etiquetas == [ETIQUETA_WHATSAPP]


def test_derivacion_al_proveedor_no_da_enlace_ni_etiqueta() -> None:
    motor, buzon, responder = _entorno([_Turno("derivar_bajo_el_minimo", "derivada")])
    _atender(motor, buzon, responder, {})
    assert responder.enviados == ["Al proveedor."]
    assert responder.etiquetas == []


def test_tras_derivar_el_bot_sigue_en_conversacion_nueva_y_repite_el_enlace() -> None:
    motor, buzon, responder = _entorno(
        [
            _Turno("derivar_fuera_de_catalogo", "derivada"),
            _Turno("estado_contacto", "contacto"),
        ]
    )
    estados: dict[str, EstadoBot] = {}
    _atender(motor, buzon, responder, estados)
    assert _atender(motor, buzon, responder, estados, "otra vez el precio") is True
    assert motor.iniciados == 1  # conversación nueva del motor, sin saludo
    assert responder.enviados[1] == ENLACE  # sin pedir nombre, email ni celular
