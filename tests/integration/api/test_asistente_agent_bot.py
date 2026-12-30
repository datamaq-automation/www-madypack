# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot.py
"""Agent Bot «MadyBot» de Chatwoot (T6b): endpoint firmado, respuesta y silencio en derivada."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.adapters.asistente.gateways.faq_yaml import cargar_textos
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.routers.asistente import agent_bot
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.unit.catalogo.vigente import CATALOGO

SECRETO = "secreto-del-agent-bot-de-prueba"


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
    def __init__(self) -> None:
        self.enviados: list[tuple[str, str]] = []

    def responder(self, conversacion_remota_id: str, contenido: str) -> str | None:
        self.enviados.append((conversacion_remota_id, contenido))
        return f"msg-{len(self.enviados)}"

    def etiquetar(self, _conversacion_remota_id: str, _etiqueta: str) -> None:
        pass

    def tiene_persona(self, _remota: str, _limite: float) -> bool | None:
        return False

    def leer_etiquetas(self, _conversacion_remota_id: str) -> frozenset[str] | None:
        return frozenset()


class _Notificador:
    def notificar(self, _sesion_id: str, _payload: dict[str, str]) -> None:
        return None


def _conversar() -> Conversar:
    return Conversar(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)


def _firmar(cuerpo: bytes, ts: str) -> str:
    mac = hmac.new(SECRETO.encode(), f"{ts}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def _evento(remota: str, **cambios: object) -> dict[str, object]:
    base: dict[str, object] = {
        "event": "message_created",
        "message_type": "incoming",
        "content": "hola",
        "sender": {"type": "contact", "id": 7},
        "conversation": {"id": remota},
    }
    base.update(cambios)
    return base


def _cliente(responder: _Responder) -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
    buzon = BuzonChatwootMemoriaGateway()
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            _conversar(),
            lambda _r, _t: None,
            cargar_textos(),
            chatwoot=buzon,
            agente_bot=responder,
            secreto_agent_bot=SECRETO,
        )
    )
    return TestClient(app), buzon


def _post(cliente: TestClient, evento: dict[str, object], ts: str, firma: str) -> object:
    cuerpo = json.dumps(evento).encode()
    return cliente.post(
        "/api/asistente/agent-bot",
        content=cuerpo,
        headers={"X-Chatwoot-Timestamp": ts, "X-Chatwoot-Signature": firma},
    )


def test_firma_valida_y_mensaje_del_visitante_recibe_respuesta_del_bot() -> None:
    responder = _Responder()
    cliente, buzon = _cliente(responder)
    id_: str = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    remota = buzon.iniciar_conversacion(id_) or ""  # la crea el primer mensaje del visitante
    cuerpo = json.dumps(_evento(remota)).encode()
    ts = str(int(time.time()))
    resp = _post(cliente, _evento(remota), ts, _firmar(cuerpo, ts))
    assert resp.json() == {"ok": True, "respondio": True}  # type: ignore[attr-defined]
    assert responder.enviados[0][0] == remota and responder.enviados[0][1]
    nuevos, _ = buzon.mensajes_operador(id_)
    assert nuevos[0].contenido == responder.enviados[0][1]


def test_firma_mala_vencida_o_ausente_responde_401() -> None:
    responder = _Responder()
    cliente, _ = _cliente(responder)
    ts = str(int(time.time()))
    malas = [
        _post(cliente, _evento("cw-1"), ts, "sha256=00"),
        _post(cliente, _evento("cw-1"), str(int(time.time()) - 3600), "sha256=00"),
        cliente.post("/api/asistente/agent-bot", json=_evento("cw-1")),
    ]
    assert [m.status_code for m in malas] == [401, 401, 401]
    assert responder.enviados == []


@pytest.mark.parametrize(
    "evento",
    [
        _evento("cw-1", conversation="cw-1"),
        _evento("cw-1", conversation=["cw-1"]),
        _evento("cw-1", sender="ana"),
        _evento("cw-1", message_type="outgoing", sender=["user"]),
        [1, 2],
        "texto",
        None,
    ],
)
def test_un_evento_firmado_con_formato_inesperado_se_ignora(evento: object) -> None:
    responder = _Responder()
    cliente, _ = _cliente(responder)
    cuerpo = json.dumps(evento).encode()
    ts = str(int(time.time()))
    cabeceras = {"X-Chatwoot-Timestamp": ts, "X-Chatwoot-Signature": _firmar(cuerpo, ts)}
    resp = cliente.post("/api/asistente/agent-bot", content=cuerpo, headers=cabeceras)
    assert (resp.status_code, resp.json()) == (200, {"ok": True, "respondio": False})
    assert responder.enviados == []


@pytest.mark.parametrize("error", [ValueError, RecursionError])
def test_un_evento_firmado_que_no_se_puede_leer_se_rechaza(
    monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    responder = _Responder()
    cliente, _ = _cliente(responder)
    ts = str(int(time.time()))
    cabeceras = {"X-Chatwoot-Timestamp": ts, "X-Chatwoot-Signature": _firmar(b"{}", ts)}
    monkeypatch.setattr(f"{agent_bot.__name__}.json.loads", Mock(side_effect=error))
    resp = cliente.post("/api/asistente/agent-bot", content=b"{}", headers=cabeceras)
    monkeypatch.undo()
    assert (resp.status_code, resp.json()) == (400, {"ok": False})
    assert responder.enviados == []


def test_sin_secreto_el_endpoint_no_se_monta() -> None:
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            _conversar(),
            lambda _r, _t: None,
            cargar_textos(),
            chatwoot=BuzonChatwootMemoriaGateway(),
            agente_bot=_Responder(),
            secreto_agent_bot="",
        )
    )
    assert TestClient(app).post("/api/asistente/agent-bot", json=_evento("cw-1")).status_code == 404


def test_outgoing_y_mensajes_del_bot_se_ignoran() -> None:
    responder = _Responder()
    buzon = BuzonChatwootMemoriaGateway()
    remota = buzon.iniciar_conversacion("sesion-x") or ""
    casos = [
        _evento(remota, message_type="outgoing"),
        _evento(remota, sender={"type": "agent_bot", "id": 3}),
        _evento(remota, sender={"type": "user", "id": 2}),
        _evento(remota, event="conversation_created"),
    ]
    for evento in casos:
        assert not procesar_evento(
            evento, _conversar(), buzon, responder, cargar_textos(), _Notificador()
        ).respondio
    assert responder.enviados == []


def test_conversacion_derivada_no_recibe_respuesta_del_bot() -> None:
    class _ConversarDerivada:
        def estado_actual(self, _id: str) -> str:
            return "derivada"

    buzon = BuzonChatwootMemoriaGateway()
    remota = buzon.iniciar_conversacion("sesion-x") or ""
    responder = _Responder()
    assert not procesar_evento(
        _evento(remota),
        _ConversarDerivada(),  # type: ignore[arg-type]
        buzon,
        responder,
        cargar_textos(),
        _Notificador(),
    ).respondio
    assert responder.enviados == []
