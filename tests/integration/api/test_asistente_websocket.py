# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_websocket.py
"""Pruebas de WebSocket del asistente: siempre habilitado, el polling es respaldo (#259)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.integration.api.test_asistente_chatwoot import _CotizadorFijo, _RelojFijo, _RepoMemoria
from tests.unit.catalogo.vigente import CATALOGO


def _app_ws() -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
    reloj = _RelojFijo(datetime(2026, 12, 15, 12, 0, tzinfo=UTC))
    conversar = Conversar(_RepoMemoria(), _CotizadorFijo(), reloj, faq=None, catalogo=CATALOGO)
    buzon = BuzonChatwootMemoriaGateway()
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            {"saludo": "Hola"},
            chatwoot=buzon,
            secreto_webhook="sec-ws",
        )
    )
    return TestClient(app), buzon


def test_websocket_entrega_mensajes_de_webhook_en_tiempo_real() -> None:
    cliente, buzon = _app_ws()
    sesion_id = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    remota_id = str(buzon.iniciar_conversacion(sesion_id))

    with cliente.websocket_connect(f"/api/asistente/conversaciones/{sesion_id}/ws") as ws:
        cuerpo = json.dumps(
            {
                "event": "message_created",
                "id": 901,
                "message_type": "outgoing",
                "content": "Hola por WS",
                "conversation": {"id": remota_id},
                "sender": {"type": "user"},
            }
        ).encode("utf-8")
        r = cliente.post(
            "/api/asistente/webhook/chatwoot/sec-ws",
            content=cuerpo,
            headers={"Content-Type": "application/json"},
        )
        assert r.status_code == 200 and r.json()["registrado"] is True
        assert ws.receive_json() == {"id": "901", "texto": "Hola por WS"}
