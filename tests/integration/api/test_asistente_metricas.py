# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_metricas.py
"""Métricas internas del Agent Bot (T8c): contadores por motivo y ruta cerrada por defecto."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.controllers.metricas import ContadoresController
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.unit.catalogo.vigente import CATALOGO

TOKEN = "token-metricas-de-prueba-0123456789"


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


class _Responder:
    def responder(self, _remota: str, _contenido: str) -> str | None:
        return "m1"

    def etiquetar(self, _remota: str, _etiqueta: str) -> None:
        return None

    def tiene_persona(self, _remota: str, _limite: float) -> bool | None:
        return False

    def leer_etiquetas(self, _remota: str) -> frozenset[str] | None:
        return frozenset()


class _Notificador:
    def notificar(self, _sesion: str, _payload: dict[str, str]) -> None:
        return None


def test_contadores_cuentan_respondidos_ignorados_y_errores_sin_datos() -> None:
    c = ContadoresController()
    c.registrar(True, "respondio")
    c.registrar(False, "ignorado_outgoing")
    c.registrar(False, "ignorado_outgoing")
    c.registrar(False, "error_chatwoot")
    assert c.snapshot() == {
        "eventos": 4,
        "respondidos": 1,
        "errores_chatwoot": 1,
        "ignorados_por_motivo": {"ignorado_outgoing": 2, "error_chatwoot": 1},
    }


def test_procesar_evento_suma_en_los_contadores_del_agent_bot() -> None:
    c = ContadoresController()
    evento = {
        "event": "message_created",
        "message_type": "outgoing",
        "sender": {"type": "agent_bot"},
        "conversation": {"id": 9, "status": "pending"},
        "content": "hola",
    }
    motor: Any = None
    procesar_evento(
        evento, motor, BuzonChatwootMemoriaGateway(), _Responder(), {}, _Notificador(), contadores=c
    )
    assert c.snapshot()["ignorados_por_motivo"] == {"ignorado_outgoing": 1}


def _app(metricas_token: str) -> TestClient:
    conversar = Conversar(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            {"saludo": "Hola"},
            chatwoot=BuzonChatwootMemoriaGateway(),
            secreto_webhook="s",
            metricas_token=metricas_token,
        )
    )
    return TestClient(app)


def test_la_ruta_de_metricas_no_se_monta_sin_token() -> None:
    assert (
        _app("").get("/api/asistente/metricas", headers={"x-metricas-token": ""}).status_code == 404
    )


def test_la_ruta_de_metricas_responde_con_el_token_y_404_sin_el() -> None:
    cliente = _app(TOKEN)
    assert cliente.get("/api/asistente/metricas").status_code == 404
    assert (
        cliente.get("/api/asistente/metricas", headers={"x-metricas-token": "otro"}).status_code
        == 404
    )
    bien = cliente.get("/api/asistente/metricas", headers={"x-metricas-token": TOKEN})
    assert bien.status_code == 200
    assert set(bien.json()) == {
        "eventos",
        "respondidos",
        "errores_chatwoot",
        "ignorados_por_motivo",
    }
