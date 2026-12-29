# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_webhook_cerrado.py
"""El webhook de Chatwoot falla cerrado (decisión técnica de la orquestadora, 16/12).

Sin CHATWOOT_WEBHOOK_SECRET la ruta no se monta y el arranque deja un error en el log.
Con el secreto, solo entra quien conoce el token de la URL: token malo da 401; sin token, 404.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente import chatwoot_rutas
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.unit.catalogo.vigente import CATALOGO

RUTA = "/api/asistente/webhook/chatwoot"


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
    def ahora(self) -> datetime:
        return datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def _cliente(secreto: str, con_chatwoot: bool) -> TestClient:
    conversar = Conversar(
        _RepoMemoria(), _CotizadorFijo(), _RelojFijo(), faq=None, catalogo=CATALOGO
    )
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            {"saludo": "Hola"},
            chatwoot=BuzonChatwootMemoriaGateway() if con_chatwoot else None,
            secreto_webhook=secreto,
        )
    )
    return TestClient(app)


def test_chatwoot_sin_secreto_no_monta_el_webhook_y_lo_registra(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR, logger="asistente"):
        cliente = _cliente(secreto="", con_chatwoot=True)
    assert any("CHATWOOT_WEBHOOK_SECRET" in r.getMessage() for r in caplog.records)
    # Sin el secreto la ruta no existe: ni con cuerpo ni con cualquier token responde.
    assert cliente.post(f"{RUTA}/algo", content=b"{}").status_code == 404
    assert cliente.post(RUTA, content=b"{}").status_code == 404


def test_sin_chatwoot_y_sin_secreto_tampoco_hay_webhook() -> None:
    cliente = _cliente(secreto="", con_chatwoot=False)
    assert cliente.post(f"{RUTA}/algo", content=b"{}").status_code == 404


def test_con_secreto_el_token_malo_da_401_y_el_bueno_pasa() -> None:
    cliente = _cliente(secreto="token-de-prueba-largo-0123456789", con_chatwoot=True)
    cuerpo = b'{"event":"otro"}'
    assert cliente.post(f"{RUTA}/token-incorrecto", content=cuerpo).status_code == 401
    bueno = cliente.post(f"{RUTA}/token-de-prueba-largo-0123456789", content=cuerpo)
    assert bueno.status_code == 200


_DEL_EQUIPO = {
    "event": "message_created",
    "message_type": "outgoing",
    "content": "hola",
    "sender": {"type": "user"},
    "conversation": {"id": 1},
}


@pytest.mark.parametrize(
    "evento",
    [
        {**_DEL_EQUIPO, "conversation": "cw-1"},
        {**_DEL_EQUIPO, "conversation": ["cw-1"]},
        {**_DEL_EQUIPO, "sender": "ana"},
        [1, 2],
        "texto",
        None,
    ],
)
def test_un_evento_con_formato_inesperado_se_ignora(evento: object) -> None:
    respuesta = _cliente("secreto-de-prueba", True).post(
        f"{RUTA}/secreto-de-prueba", content=json.dumps(evento).encode()
    )
    assert (respuesta.status_code, respuesta.json()) == (200, {"ok": True, "registrado": False})


@pytest.mark.parametrize("error", [ValueError, RecursionError])
def test_un_evento_que_no_se_puede_leer_se_rechaza(
    monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    cliente = _cliente("secreto-de-prueba", True)
    monkeypatch.setattr(f"{chatwoot_rutas.__name__}.json.loads", Mock(side_effect=error))
    respuesta = cliente.post(f"{RUTA}/secreto-de-prueba", content=b"{}")
    monkeypatch.undo()
    assert (respuesta.status_code, respuesta.json()) == (400, {"ok": False})
