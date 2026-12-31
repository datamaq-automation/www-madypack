# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_chat_sin_bloqueo.py
"""El WebSocket y el webhook de la bandeja no frenan al resto del sitio mientras esperan (#540)."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import (
    BuzonChatwootMemoriaGateway,
    EstadoChatwootMemoriaGateway,
)
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.fastapi.routers.asistente.chatwoot_rutas import (
    NotificadorWs,
    registrar_rutas_chatwoot,
)
from src.infrastructure.sqlite.repositories import chatwoot as repositorio

SECRETO = "secreto-de-prueba-para-el-webhook-del-canal"
WEBHOOK = f"/api/asistente/webhook/chatwoot/{SECRETO}"


def _app(buzon: BuzonChatwootMemoriaGateway) -> FastAPI:
    router = APIRouter(prefix="/api/asistente")
    registrar_rutas_chatwoot(router, buzon, SECRETO, NotificadorWs())
    app = FastAPI()
    app.include_router(router)

    @app.get("/otra")
    async def otra() -> dict[str, bool]:
        return {"ok": True}

    return app


def _evento(mensaje_id: int, texto: str) -> bytes:
    return json.dumps(
        {
            "event": "message_created",
            "id": mensaje_id,
            "message_type": "outgoing",
            "content": texto,
            "conversation": {"id": "562"},
            "sender": {"type": "user"},
        }
    ).encode("utf-8")


def _cliente_async(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://sitio.test")


def test_con_la_base_tomada_otra_ruta_responde(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repositorio, "_ESPERA_SEG", 3)
    ruta = tmp_path / "asistente.sqlite"
    estado = repositorio.EstadoChatwootSQLite(ruta)
    estado.vincular("sesion-1", "562", "contacto-1")
    app = _app(BuzonChatwootMemoriaGateway(estado))

    async def escenario() -> None:
        async with _cliente_async(app) as cliente:
            with closing(sqlite3.connect(ruta)) as otro:
                otro.execute("BEGIN IMMEDIATE")  # otra escritura tiene tomada la base
                webhook = asyncio.create_task(cliente.post(WEBHOOK, content=_evento(1, "Hola")))
                await asyncio.sleep(0.2)
                assert (await cliente.get("/otra")).status_code == 200
                assert not webhook.done()  # sigue esperando la base, sin frenar a las demás
                otro.rollback()
            assert (await webhook).json() == {"ok": True, "registrado": True}

    asyncio.run(escenario())
    assert [m.contenido for m in estado.entrantes("sesion-1", 0)[0]] == ["Hola"]


class _LecturaLenta(BuzonChatwootMemoriaGateway):
    def __init__(self) -> None:
        super().__init__()
        self.leyendo = threading.Event()
        self.soltar = threading.Event()
        self.soltada_a_tiempo: bool | None = None

    def mensajes_operador(
        self, sesion_id: str, *, desde: int = 0
    ) -> tuple[list[MensajeOperador], int]:
        if self.soltada_a_tiempo is None:
            self.leyendo.set()
            self.soltada_a_tiempo = self.soltar.wait(timeout=3)
        return super().mensajes_operador(sesion_id, desde=desde)


def test_mientras_el_websocket_lee_la_base_otra_ruta_responde() -> None:
    buzon = _LecturaLenta()
    ws = "/api/asistente/conversaciones/sesion-1/ws"
    # El `with` del cliente deja un solo bucle de eventos para todo.
    with TestClient(_app(buzon)) as cliente, cliente.websocket_connect(ws):
        assert buzon.leyendo.wait(timeout=3)
        assert cliente.get("/otra").status_code == 200
        buzon.soltar.set()
    assert buzon.soltada_a_tiempo is True


class _PrimeraEscrituraLenta(EstadoChatwootMemoriaGateway):
    def encolar(self, sesion_id: str, mensaje: MensajeOperador) -> bool:
        if mensaje.id == "1":
            time.sleep(0.3)
        return super().encolar(sesion_id, mensaje)


def test_los_mensajes_de_una_conversacion_se_guardan_en_el_orden_de_llegada() -> None:
    estado = _PrimeraEscrituraLenta()
    estado.vincular("sesion-1", "562", "contacto-1")
    app = _app(BuzonChatwootMemoriaGateway(estado))

    async def escenario() -> None:
        async with _cliente_async(app) as cliente:
            primero = asyncio.create_task(cliente.post(WEBHOOK, content=_evento(1, "uno")))
            await asyncio.sleep(0.05)
            await cliente.post(WEBHOOK, content=_evento(2, "dos"))
            await primero

    asyncio.run(escenario())
    assert [m.contenido for m in estado.entrantes("sesion-1", 0)[0]] == ["uno", "dos"]
