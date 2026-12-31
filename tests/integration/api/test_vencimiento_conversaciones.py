# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_vencimiento_conversaciones.py
"""Vencimiento de conversaciones inactivas del chat."""

from __future__ import annotations

import contextlib
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.dependencies.vigencia import VencimientoConversaciones
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.vigencia import ActividadSQLite
from starlette.websockets import WebSocketDisconnect

from tests.unit.application.fakes import RelojFijo

HORA = 3600
BASE = "/api/asistente/conversaciones"


def test_vence_tras_24_horas_sin_actividad_y_no_borra(tmp_path: Path) -> None:
    ajustes = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        es_whatsapp=False,
        ruta_base_datos=tmp_path / "base.db",
    )
    reloj = RelojFijo()
    cliente = TestClient(crear_app(ajustes, reloj=reloj))
    id_ = cliente.post(BASE, json={}).json()["id"]
    mensajes = f"{BASE}/{id_}/mensajes"

    for _ in range(2):  # cada mensaje renueva el plazo
        reloj.avanzar(23 * HORA)
        assert cliente.post(mensajes, json={"texto": "hola"}).status_code == 200
    reloj.avanzar(25 * HORA)
    vencida = cliente.get(mensajes)
    assert vencida.status_code == 404  # la consulta periódica se entera y corta
    assert vencida.json()["mensajes"] == []
    assert cliente.post(mensajes, json={"texto": "hola"}).status_code == 404
    assert cliente.post(f"{BASE}/{id_}/contacto", json={}).status_code != 200
    assert ActividadSQLite(tmp_path / "base.db").ultima(id_) is not None


class _Actividad(ActividadSQLite):
    def __init__(self, reloj: RelojFijo) -> None:
        self.momento = reloj.ahora()

    def ultima(self, id_: str):  # type: ignore[no-untyped-def]
        return self.momento


def test_un_websocket_abierto_se_cierra_al_vencer() -> None:
    reloj = RelojFijo()
    app = FastAPI()
    vistos: list[str] = []

    @app.websocket(BASE + "/{id_}/ws")
    async def ws(websocket: WebSocket, id_: str) -> None:
        vistos.append(id_)
        await websocket.accept()
        await websocket.send_text("listo")
        with contextlib.suppress(WebSocketDisconnect):
            while True:
                await websocket.receive_text()

    app.add_middleware(
        VencimientoConversaciones,
        actividad=_Actividad(reloj),
        plazo=timedelta(hours=24),
        ahora=reloj.ahora,
        revision_ws_seg=0.05,
    )
    cliente = TestClient(app)
    with cliente.websocket_connect(f"{BASE}/abc/ws") as socket:
        assert socket.receive_text() == "listo"
        reloj.avanzar(25 * HORA)
        with pytest.raises(WebSocketDisconnect):
            socket.receive_text()
    with cliente.websocket_connect(f"{BASE}/abc/ws") as socket:
        assert socket.receive_text() == "listo"
    assert vistos == ["abc", "vencida"]
