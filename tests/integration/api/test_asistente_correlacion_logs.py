# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_correlacion_logs.py
"""Correlación en los logs del modo Chatwoot (T8a): conversacion (Chatwoot) ↔ sesion (widget).

Cada línea lleva el id de la conversación de Chatwoot y el prefijo de la sesión del widget, y nunca
el texto del mensaje.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.unit.catalogo.vigente import CATALOGO

TEXTO_VISITANTE = "necesito cotizar bolsas secretas"
TEXTO_OPERADOR = "Soy un asesor de confianza"


class _Repo:
    def __init__(self) -> None:
        self.datos: dict[str, Conversacion] = {}

    def guardar(self, id: str, conversacion: Conversacion, _momento: datetime) -> None:
        self.datos[id] = conversacion

    def obtener(self, id: str) -> Conversacion | None:
        return self.datos.get(id)

    def registrar_no_entendido(self, _mensaje: str, _momento: datetime) -> None:
        return None


class _Cotizador:
    def precio(self, _slots: Slots) -> Decimal | None:
        return None


class _Reloj:
    def ahora(self) -> datetime:
        return datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def cliente_y_buzon(
    caplog: pytest.LogCaptureFixture,
) -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
    caplog.set_level(logging.INFO, logger="asistente")
    conversar = Conversar(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)
    buzon = BuzonChatwootMemoriaGateway()
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar, lambda _r, _t: None, {"saludo": "Hola"}, chatwoot=buzon, secreto_webhook="s"
        )
    )
    return TestClient(app), buzon


def test_inicio_y_mensaje_del_widget_quedan_correlacionados_sin_texto(
    cliente_y_buzon: tuple[TestClient, BuzonChatwootMemoriaGateway],
    caplog: pytest.LogCaptureFixture,
) -> None:
    cliente, buzon = cliente_y_buzon
    sesion_id = cliente.post("/api/asistente/conversaciones", json={"token": ""}).json()["id"]
    cliente.post(
        f"/api/asistente/conversaciones/{sesion_id}/mensajes", json={"texto": TEXTO_VISITANTE}
    )
    remota_id = str(buzon.estado.remota_de(sesion_id))

    texto = caplog.text
    assert f"sesion={sesion_id[:8]} conversacion={remota_id}" in texto
    assert TEXTO_VISITANTE not in texto


def test_webhook_de_bandeja_registra_conversacion_y_sesion_sin_texto(
    cliente_y_buzon: tuple[TestClient, BuzonChatwootMemoriaGateway],
    caplog: pytest.LogCaptureFixture,
) -> None:
    cliente, buzon = cliente_y_buzon
    sesion_id = cliente.post("/api/asistente/conversaciones", json={"token": ""}).json()["id"]
    remota_id = str(buzon.iniciar_conversacion(sesion_id))
    cuerpo = json.dumps(
        {
            "event": "message_created",
            "id": 501,
            "message_type": "outgoing",
            "content": TEXTO_OPERADOR,
            "conversation": {"id": remota_id},
            "sender": {"type": "user"},
        }
    ).encode("utf-8")
    cliente.post(
        "/api/asistente/webhook/chatwoot/s",
        content=cuerpo,
        headers={"Content-Type": "application/json"},
    )

    texto = caplog.text
    assert (
        f"asistente webhook bandeja registrado=True conversacion={remota_id} sesion={sesion_id[:8]}"
        in texto
    )
    assert TEXTO_OPERADOR not in texto
