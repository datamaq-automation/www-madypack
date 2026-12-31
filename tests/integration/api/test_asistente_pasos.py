# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_pasos.py
"""Pasos del recorrido que califica: en el aviso al widget y en los contadores por día (#598)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.controllers.decision_agent_bot import registrar_decision
from src.adapters.asistente.controllers.metricas import ContadoresController
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.dtos.conversacion import DecisionBotResponse
from src.domain.asistente.services.califica import pasos_del_turno
from src.infrastructure.fastapi.routers.asistente.chatwoot_rutas import (
    NotificadorWs,
    registrar_rutas_chatwoot,
)
from src.infrastructure.sqlite.repositories.chatwoot import ContadoresSQLite, EstadoChatwootSQLite

from tests.integration.api.test_asistente_agent_bot_decisiones import TEXTOS
from tests.integration.api.test_asistente_recorrido_califica import _ConMotor, _publicado
from tests.unit.asistente.test_recorrido_califica import PEDIDO, _Chat

HOY = date(2030, 1, 15)


@pytest.mark.parametrize(
    ("antes", "despues", "clave", "pasos"),
    [
        ("saludo", "saludo", "faq_envios", ()),
        ("saludo", "pedido", "saludo", ("empezo",)),
        ("saludo", "confirmacion", "confirmar", ("empezo", "termino")),
        ("cierre", "pedido", "preguntar_medida", ("empezo",)),
        ("cierre", "cierre", "ya_tenes_enlace", ()),
        ("cierre", "cierre", "califica", ()),
        ("pedido", "confirmacion", "confirmar", ("termino",)),
        ("confirmacion", "confirmacion", "faq_envios", ()),
        ("confirmacion", "cierre", "califica", ("califico",)),
        ("saludo", "pedido", "no_califica_minimo", ("empezo", "no_califico_minimo")),
        ("pedido", "pedido", "no_califica_medida", ("no_califico_medida",)),
    ],
)
def test_pasos_de_un_turno(antes: str, despues: str, clave: str, pasos: tuple[str, ...]) -> None:
    assert pasos_del_turno(antes, despues, clave) == pasos


def test_apagado_el_turno_no_lleva_pasos() -> None:
    chat = _Chat(regla=None)
    turno = chat.caso.mensaje(chat.id, f"2000 {PEDIDO}")
    assert turno is not None and turno.pasos == ()


def test_los_pasos_se_guardan_con_la_respuesta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(TEXTOS, "confirmar", "¿Confirmás {dato}?")
    mundo = _ConMotor()
    _publicado(mundo, f"2000 {PEDIDO}")
    _publicado(mundo, "sí")
    assert mundo.pasos_guardados == ["empezo,termino", "califico"]


@pytest.mark.parametrize("canal", ["sondeo", "websocket"])
def test_el_widget_recibe_los_pasos_por_los_dos_canales(tmp_path: Path, canal: str) -> None:
    bandeja = BuzonChatwootMemoriaGateway(EstadoChatwootSQLite(tmp_path / "base.db"))
    remota = bandeja.iniciar_conversacion("sesion-1")
    assert remota is not None
    bandeja.registrar_mensaje_operador(remota, "Hola", mensaje_id="m1", pasos="empezo")
    bandeja.registrar_mensaje_operador(remota, "Te contesta una persona", mensaje_id="m2")
    router = APIRouter()
    registrar_rutas_chatwoot(router, bandeja, "", NotificadorWs())
    app = FastAPI()
    app.include_router(router)
    cliente = TestClient(app)
    if canal == "sondeo":
        mensajes = cliente.get("/conversaciones/sesion-1/mensajes").json()["mensajes"]
    else:
        with cliente.websocket_connect("/conversaciones/sesion-1/ws") as ws:
            mensajes = [ws.receive_json(), ws.receive_json()]
    assert mensajes == [
        {"id": "m1", "texto": "Hola", "pasos": "empezo"},
        {"id": "m2", "texto": "Te contesta una persona"},
    ]


def test_los_contadores_suman_por_paso_y_por_dia(tmp_path: Path) -> None:
    almacen = ContadoresSQLite(tmp_path / "base.db")
    contadores = ContadoresController(almacen, hoy=lambda: HOY)
    evento: dict[str, Any] = {"event": "message_created", "conversation": {"id": 77}}
    for pasos in (("empezo", "termino"), ("califico",), ("empezo",), ()):
        decision = DecisionBotResponse(True, "respondio", pasos=pasos)
        registrar_decision(evento, decision, contadores)
    assert contadores.snapshot()["pasos"] == {
        "2030-01-15": {"empezo": 2, "termino": 1, "califico": 1}
    }
    assert all("77" not in clave for clave in almacen.leer())


def test_sin_pasos_las_metricas_quedan_como_antes() -> None:
    assert "pasos" not in ContadoresController().snapshot()
