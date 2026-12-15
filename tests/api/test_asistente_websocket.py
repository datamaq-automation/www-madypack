# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas de WebSocket del asistente y bandera ASISTENTE_WEBSOCKET_HABILITADO (#259)."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from adapters.asistente.controllers.api import crear_router_asistente
from application.asistente.gateways.chatwoot import BuzonChatwootEnMemoria
from application.asistente.use_cases.conversar import Conversar
from tests.api.test_asistente_chatwoot import _CotizadorFijo, _RelojFijo, _RepoMemoria
from tests.api.test_rutas import _ajustes, _cliente


def _app_ws(*, websocket_habilitado: bool) -> tuple[TestClient, BuzonChatwootEnMemoria]:
    reloj = _RelojFijo(datetime(2026, 12, 15, 12, 0, tzinfo=UTC))
    conversar = Conversar(_RepoMemoria(), _CotizadorFijo(), reloj, faq=None)
    buzon = BuzonChatwootEnMemoria()
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            {"saludo": "Hola"},
            chatwoot=buzon,
            secreto_webhook="sec-ws",
            websocket_habilitado=websocket_habilitado,
        )
    )
    return TestClient(app), buzon


def test_configuracion_expone_asistente_websocket(tmp_path: Path) -> None:
    apagado = _cliente(tmp_path, ajustes=_ajustes(tmp_path))[0]
    assert apagado.get("/api/configuracion").json()["asistente_websocket"] is False

    prendido = _cliente(tmp_path, ajustes=_ajustes(tmp_path, asistente_websocket_habilitado=True))[
        0
    ]
    assert prendido.get("/api/configuracion").json()["asistente_websocket"] is True


def test_websocket_se_cierra_si_esta_deshabilitado() -> None:
    cliente, _ = _app_ws(websocket_habilitado=False)
    sesion_id = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    with (
        pytest.raises(WebSocketDisconnect) as exc,
        cliente.websocket_connect(f"/api/asistente/conversaciones/{sesion_id}/ws"),
    ):
        pass
    assert exc.value.code == 1008


def test_websocket_entrega_mensajes_de_webhook_en_tiempo_real() -> None:
    cliente, buzon = _app_ws(websocket_habilitado=True)
    sesion_id = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    remota_id = buzon.conversaciones[sesion_id]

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
        firma = hmac.new(b"sec-ws", cuerpo, hashlib.sha256).hexdigest()
        r = cliente.post(
            "/api/asistente/webhook/chatwoot",
            content=cuerpo,
            headers={"X-Chatwoot-Signature": firma, "Content-Type": "application/json"},
        )
        assert r.status_code == 200 and r.json()["registrado"] is True
        assert ws.receive_json() == {"id": "901", "texto": "Hola por WS"}
