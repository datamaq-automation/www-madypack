# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_whatsapp_derivacion.py
"""Derivación a WhatsApp de ventas desde el Agent Bot (T6b): enlace y etiqueta."""

from __future__ import annotations

from typing import Any

from src.adapters.asistente.controllers.estados_bot import (
    EstadosBotMemoriaController,
)
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.agent_bot import ETIQUETA_WHATSAPP
from src.domain.asistente.entities import EstadoBot
from src.domain.asistente.ports import EstadosBotRepository
from src.domain.asistente.value_objects import PoliticaWhatsApp, Respuesta
from src.infrastructure.fastapi.routers.asistente.agent_bot import (
    procesar_evento,
)

ENLACE = "https://api.whatsapp.com/send/?ref=prueba"
MOTIVOS = frozenset({"fuera_de_catalogo", "precio_con_datos", "pedido_cliente"})
TEXTOS = {"derivar_fuera_de_catalogo": "Te derivo.", "derivar_bajo_el_minimo": "Al proveedor."}


class _Turno:
    sigue = False
    pasos: tuple[str, ...] = ()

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
        self.etiquetas_actuales: frozenset[str] | None = frozenset()

    def responder(self, _remota: str, contenido: str) -> str | None:
        self.enviados.append(contenido)
        return f"msg-{len(self.enviados)}"

    def etiquetar(self, _remota: str, etiqueta: str) -> None:
        self.etiquetas.append(etiqueta)

    def tiene_persona(self, _remota: str, _limite: float) -> bool | None:
        return False

    def leer_etiquetas(self, _remota: str) -> frozenset[str] | None:
        return self.etiquetas_actuales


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


def _entorno(turnos: list[_Turno]) -> tuple[_Motor, BuzonChatwootMemoriaGateway, _Responder]:
    buzon = BuzonChatwootMemoriaGateway()
    buzon.iniciar_conversacion("sesion-1")
    return _Motor(turnos), buzon, _Responder()


def _politica() -> PoliticaWhatsApp:
    return PoliticaWhatsApp(motivos=MOTIVOS, enlace=lambda _ref, _motivo: ENLACE)


def _atender(
    motor: Any,
    buzon: BuzonChatwootMemoriaGateway,
    responder: _Responder,
    estados: EstadosBotRepository,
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
    ).respondio


def test_derivacion_con_motivo_de_whatsapp_manda_enlace_y_etiqueta() -> None:
    motor, buzon, responder = _entorno([_Turno("derivar_fuera_de_catalogo", "derivada")])
    assert _atender(motor, buzon, responder, EstadosBotMemoriaController()) is True
    assert responder.enviados == [f"Te derivo.\n{ENLACE}"]
    assert responder.etiquetas == [ETIQUETA_WHATSAPP]


def test_derivacion_al_proveedor_no_da_enlace_ni_etiqueta() -> None:
    motor, buzon, responder = _entorno([_Turno("derivar_bajo_el_minimo", "derivada")])
    _atender(motor, buzon, responder, EstadosBotMemoriaController())
    assert responder.enviados == ["Al proveedor."]
    assert responder.etiquetas == []


def test_tras_derivar_el_bot_sigue_en_conversacion_nueva_y_repite_el_enlace() -> None:
    motor, buzon, responder = _entorno(
        [
            _Turno("derivar_fuera_de_catalogo", "derivada"),
            _Turno("estado_contacto", "contacto"),
        ]
    )
    estados = EstadosBotMemoriaController()
    _atender(motor, buzon, responder, estados)
    assert _atender(motor, buzon, responder, estados, "otra vez el precio") is True
    assert motor.iniciados == 1  # conversación nueva del motor, sin saludo
    assert responder.enviados[1] == ENLACE  # sin pedir nombre, email ni celular


def test_endpoint_con_politica_manda_el_enlace_por_la_firma_valida() -> None:
    import hashlib
    import hmac
    import json
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.adapters.asistente.gateways.faq_yaml import cargar_textos
    from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

    secreto = "secreto-de-prueba"
    motor, buzon, responder = _entorno([_Turno("derivar_fuera_de_catalogo", "derivada")])
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            motor,  # type: ignore[arg-type]
            lambda _r, _t: None,
            cargar_textos(),
            chatwoot=buzon,
            agente_bot=responder,
            secreto_agent_bot=secreto,
            politica=_politica(),
        )
    )
    cuerpo = json.dumps(_visitante_en("cw-1")).encode()
    ts = str(int(time.time()))
    firma = (
        "sha256="
        + hmac.new(secreto.encode(), f"{ts}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    )
    resp = TestClient(app).post(
        "/api/asistente/agent-bot",
        content=cuerpo,
        headers={"X-Chatwoot-Timestamp": ts, "X-Chatwoot-Signature": firma},
    )
    assert resp.json() == {"ok": True, "respondio": True}
    assert responder.enviados[0].endswith(f"\n{ENLACE}")
    assert responder.etiquetas == [ETIQUETA_WHATSAPP]


def _visitante_en(remota: str) -> dict[str, Any]:
    return {**_visitante(), "conversation": {"id": remota}}


def test_agente_humano_silencia_la_conversacion_con_etiqueta() -> None:
    motor, buzon, responder = _entorno([])  # sin turnos: si el bot respondiera, fallaría
    estados = EstadosBotMemoriaController()
    humano = {**_visitante("te atiendo yo"), "message_type": "outgoing", "sender": {"type": "user"}}
    assert (
        procesar_evento(
            humano,
            motor,  # type: ignore[arg-type]
            buzon,
            responder,
            dict(TEXTOS),
            _Notificador(),
            politica=_politica(),
            estados=estados,
        ).respondio
        is False
    )
    assert _atender(motor, buzon, responder, estados, "¿siguen ahí?") is False
    assert responder.etiquetas == ["atiende_agente"]
    assert responder.enviados == []


def _tras_reinicio(
    turnos: list[_Turno], etiquetas: frozenset[str] | None
) -> tuple[_Motor, BuzonChatwootMemoriaGateway, _Responder]:
    """Como tras un reinicio: el buzón no conoce la conversación; Chatwoot sí tiene etiquetas."""
    responder = _Responder()
    responder.etiquetas_actuales = etiquetas
    return _Motor(turnos), BuzonChatwootMemoriaGateway(), responder


def test_reinicio_con_derivado_no_saluda_y_repite_el_enlace_al_pedir_contacto() -> None:
    motor, buzon, responder = _tras_reinicio(
        [_Turno("estado_contacto", "contacto")], frozenset({ETIQUETA_WHATSAPP})
    )
    assert (
        _atender(motor, buzon, responder, EstadosBotMemoriaController(), "quiero que me contacten")
        is True
    )
    assert responder.enviados == [ENLACE]  # sin saludo y sin pedir datos otra vez
    assert motor.iniciados == 1  # sesión nueva del motor, la que hace falta para responder


def test_reinicio_con_atiende_agente_calla_y_no_guarda_nada_que_responda() -> None:
    motor, buzon, responder = _tras_reinicio([], frozenset({"atiende_agente"}))
    estados = EstadosBotMemoriaController()
    assert _atender(motor, buzon, responder, estados, "¿hay alguien?") is False
    assert _atender(motor, buzon, responder, estados, "sigo esperando") is False
    assert responder.enviados == []
    assert _estado(estados, "cw-1").silenciada is True


def test_reinicio_sin_etiquetas_atiende_con_normalidad() -> None:
    motor, buzon, responder = _tras_reinicio(
        [_Turno("derivar_fuera_de_catalogo", "derivada")], frozenset()
    )
    assert _atender(motor, buzon, responder, EstadosBotMemoriaController()) is True
    assert responder.enviados == [f"Te derivo.\n{ENLACE}"]
    assert responder.etiquetas == [ETIQUETA_WHATSAPP]


def test_si_no_se_pueden_leer_las_etiquetas_no_contesta_y_reintenta() -> None:
    motor, buzon, responder = _tras_reinicio(
        [_Turno("derivar_fuera_de_catalogo", "derivada")], None
    )
    estados = EstadosBotMemoriaController()
    assert _atender(motor, buzon, responder, estados) is False
    assert responder.enviados == []
    assert (
        estados.obtener("cw-1") is None
    )  # nada guardado: el próximo mensaje vuelve a leer las etiquetas
    responder.etiquetas_actuales = frozenset()
    assert _atender(motor, buzon, responder, estados) is True


def _estado(estados: EstadosBotRepository, remota_id: str) -> EstadoBot:
    estado = estados.obtener(remota_id)
    assert estado is not None
    return estado
