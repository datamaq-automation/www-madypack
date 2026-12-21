# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_chatwoot.py
"""Integración HTTP del asistente con CanalChatwoot, webhook con token en la ruta y polling."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.unit.catalogo.vigente import CATALOGO


class _RepoMemoria:
    def __init__(self) -> None:
        self.datos: dict[str, Conversacion] = {}

    def guardar(self, id: str, conversacion: Conversacion, _momento: datetime) -> None:
        self.datos[id] = conversacion

    def obtener(self, id: str) -> Conversacion | None:
        return self.datos.get(id)

    def registrar_no_entendido(self, _mensaje: str, _momento: datetime) -> None:
        return None


class _CotizadorFijo:
    def precio(self, _slots: Slots) -> Decimal | None:
        return None


class _RelojFijo:
    def __init__(self, momento: datetime) -> None:
        self._momento = momento

    def ahora(self) -> datetime:
        return self._momento


def _cliente(secreto: str = "secreto-cw") -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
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
            secreto_webhook=secreto,
        )
    )
    return TestClient(app), buzon


def test_flujo_chatwoot_espejo_webhook_y_polling() -> None:
    cliente, buzon = _cliente("secreto-cw")
    inicio = cliente.post("/api/asistente/conversaciones", json={"token": ""})
    assert inicio.status_code == 200
    sesion_id = inicio.json()["id"]
    remota_id = str(buzon.estado.remota_de(sesion_id))

    r_msg = cliente.post(
        f"/api/asistente/conversaciones/{sesion_id}/mensajes", json={"texto": "hola"}
    )
    assert r_msg.status_code == 200
    assert (sesion_id, "incoming", "hola") in buzon.enviados

    cuerpo = json.dumps(
        {
            "event": "message_created",
            "id": 501,
            "message_type": "outgoing",
            "content": "Soy un asesor",
            "conversation": {"id": remota_id},
            "sender": {"type": "user"},
        }
    ).encode("utf-8")

    sin_token = cliente.post(
        "/api/asistente/webhook/chatwoot",
        content=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    assert sin_token.status_code == 404

    mal_token = cliente.post(
        "/api/asistente/webhook/chatwoot/otro-token",
        content=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    assert mal_token.status_code == 401

    bien_token = cliente.post(
        "/api/asistente/webhook/chatwoot/secreto-cw",
        content=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    assert bien_token.status_code == 200 and bien_token.json() == {
        "ok": True,
        "registrado": True,
    }

    poll_1 = cliente.get(f"/api/asistente/conversaciones/{sesion_id}/mensajes?desde=0")
    assert poll_1.status_code == 200
    assert poll_1.json() == {
        "ok": True,
        "mensajes": [{"id": "501", "texto": "Soy un asesor"}],
        "siguiente": 1,
    }
    poll_2 = cliente.get(f"/api/asistente/conversaciones/{sesion_id}/mensajes?desde=1")
    assert poll_2.json() == {"ok": True, "mensajes": [], "siguiente": 1}
