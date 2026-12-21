# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_entrega_widget.py
"""Entrega al widget sin importar el worker (T9b).

Dos instancias de la app sobre la misma base SQLite se comportan como dos workers. El widget tiene
su WebSocket abierto en la instancia A; el mensaje del bot entra por el webhook de la bandeja en la
instancia B. Antes del arreglo, el aviso en memoria se perdía y el widget no recibía nada. Ahora A
lee la base cada tanto y entrega el mensaje una sola vez, sin duplicar.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway
from src.infrastructure.fastapi.routers.asistente import chatwoot_rutas
from src.infrastructure.fastapi.routers.asistente.chatwoot_rutas import (
    NotificadorWs,
    registrar_rutas_chatwoot,
)
from src.infrastructure.sqlite.repositories.chatwoot import EstadoChatwootSQLite

SECRETO = "secreto-de-prueba-para-el-webhook-del-canal"
SESION = "sesion-1"


def _transporte_que_crea(remota_id: int, source_id: str):  # type: ignore[no-untyped-def]
    def transporte(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        cuerpo = (
            {"source_id": source_id} if req.full_url.endswith("/contacts") else {"id": remota_id}
        )
        return 200, json.dumps(cuerpo).encode("utf-8")

    return transporte


def _instancia(ruta: Path, transporte=None):  # type: ignore[no-untyped-def]
    """Una «instancia» (proceso): su adaptador, su notificador en memoria y su app."""
    adaptador = ChatwootHttpGateway(
        "https://cw.ejemplo.test",
        "inbox-1",
        transporte=transporte or (lambda req, t: (200, b"{}")),
        estado=EstadoChatwootSQLite(ruta),
    )
    notificador = NotificadorWs()
    router = APIRouter(prefix="/api/asistente")
    registrar_rutas_chatwoot(router, adaptador, SECRETO, notificador)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app), adaptador


def _evento_del_bot(mensaje_id: str, texto: str, remota_id: str = "562") -> bytes:
    return json.dumps(
        {
            "event": "message_created",
            "message_type": "outgoing",
            "sender": {"type": "user"},
            "conversation": {"id": int(remota_id)},
            "content": texto,
            "id": mensaje_id,
        }
    ).encode("utf-8")


@pytest.fixture
def ritmo_rapido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chatwoot_rutas, "INTERVALO_ENTREGA_WS_SEG", 0.05)


def test_el_widget_recibe_la_respuesta_del_bot_aunque_otro_worker_la_registre(
    tmp_path: Path, ritmo_rapido: None
) -> None:
    ruta = tmp_path / "asistente.sqlite"
    worker_a, adaptador_a = _instancia(ruta, _transporte_que_crea(562, "contacto-9"))
    worker_b, _ = _instancia(ruta)
    adaptador_a.iniciar_conversacion(SESION)  # el inicio cae en A

    with worker_a.websocket_connect(f"/api/asistente/conversaciones/{SESION}/ws") as ws:
        # El evento del bot entra por el webhook de B: A no tiene el aviso en memoria.
        respuesta = worker_b.post(
            f"/api/asistente/webhook/chatwoot/{SECRETO}",
            content=_evento_del_bot("m-1", "Hola, soy Ana"),
            headers={"content-type": "application/json"},
        )
        assert respuesta.status_code == 200
        assert ws.receive_json() == {"id": "m-1", "texto": "Hola, soy Ana"}

        # Un segundo mensaje llega solo una vez: sin repetir el primero.
        worker_b.post(
            f"/api/asistente/webhook/chatwoot/{SECRETO}",
            content=_evento_del_bot("m-2", "¿En qué más te ayudo?"),
            headers={"content-type": "application/json"},
        )
        assert ws.receive_json() == {"id": "m-2", "texto": "¿En qué más te ayudo?"}


def test_el_mensaje_que_llego_antes_de_conectar_se_entrega_una_vez(
    tmp_path: Path, ritmo_rapido: None
) -> None:
    ruta = tmp_path / "asistente.sqlite"
    worker_a, adaptador_a = _instancia(ruta, _transporte_que_crea(562, "contacto-9"))
    worker_b, _ = _instancia(ruta)
    adaptador_a.iniciar_conversacion(SESION)
    worker_b.post(
        f"/api/asistente/webhook/chatwoot/{SECRETO}",
        content=_evento_del_bot("m-0", "Llegó antes"),
        headers={"content-type": "application/json"},
    )

    with worker_a.websocket_connect(f"/api/asistente/conversaciones/{SESION}/ws") as ws:
        assert ws.receive_json() == {"id": "m-0", "texto": "Llegó antes"}
        worker_b.post(
            f"/api/asistente/webhook/chatwoot/{SECRETO}",
            content=_evento_del_bot("m-1", "Después"),
            headers={"content-type": "application/json"},
        )
        assert ws.receive_json() == {"id": "m-1", "texto": "Después"}
