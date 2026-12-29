# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_modo_chatwoot.py
"""Modo del asistente con Chatwoot (T6a): con bandeja, el sitio no responde por su cuenta."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots
from src.infrastructure.fastapi.app import _config_publica
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente
from src.infrastructure.settings.config import Ajustes

from tests.unit.catalogo.vigente import CATALOGO

TEXTOS = {"bienvenida": "Hola, soy MadyBot", "preguntar_medida": "¿Qué medida?"}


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


def _cliente(con_chatwoot: bool) -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
    buzon = BuzonChatwootMemoriaGateway()
    conversar = Conversar(_Repo(), _Cotizador(), _Reloj(), faq=None, catalogo=CATALOGO)
    app = FastAPI()
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            dict(TEXTOS),
            chatwoot=buzon if con_chatwoot else None,
            secreto_webhook="",
        )
    )
    return TestClient(app), buzon


def test_sin_chatwoot_el_saludo_y_la_respuesta_son_de_madybot() -> None:
    cliente, buzon = _cliente(con_chatwoot=False)
    inicio = cliente.post("/api/asistente/conversaciones", json={})
    assert inicio.json()["respuesta"]["texto"] == "Hola, soy MadyBot"
    id_ = inicio.json()["id"]
    resp = cliente.post(f"/api/asistente/conversaciones/{id_}/mensajes", json={"texto": "hola"})
    assert resp.json()["estado"] != "chatwoot"
    assert resp.json()["respuesta"]["clave"]  # MadyBot contesta con una clave de su diálogo
    assert buzon.estado.remota_de(id_) is None and buzon.enviados == []


def test_con_chatwoot_al_abrir_se_ve_la_bienvenida_sin_mandarla_a_la_bandeja() -> None:
    cliente, buzon = _cliente(con_chatwoot=True)
    inicio = cliente.post("/api/asistente/conversaciones", json={}).json()
    assert inicio["estado"] == "chatwoot"
    assert inicio["respuesta"]["texto"] == TEXTOS["bienvenida"] != ""
    assert inicio["respuesta"]["opciones"] == []
    assert buzon.estado.remota_de(inicio["id"]) is None and buzon.enviados == []


def test_la_conversacion_se_crea_con_el_primer_mensaje_y_no_al_abrir() -> None:
    cliente, buzon = _cliente(con_chatwoot=True)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    assert buzon.estado.remota_de(id_) is None
    ruta = f"/api/asistente/conversaciones/{id_}/mensajes"
    cliente.post(ruta, json={"texto": "hola"})
    primera = buzon.estado.remota_de(id_)
    cliente.post(ruta, json={"texto": "sigo"})
    assert primera is not None and buzon.estado.remota_de(id_) == primera


def test_si_el_mensaje_no_llega_a_la_bandeja_el_visitante_ve_un_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cliente, buzon = _cliente(con_chatwoot=True)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    monkeypatch.setattr(buzon, "enviar_mensaje", lambda *_a, **_k: False)
    resp = cliente.post(f"/api/asistente/conversaciones/{id_}/mensajes", json={"texto": "hola"})
    assert (resp.status_code, resp.json()) == (502, {"ok": False})


def test_con_chatwoot_el_mensaje_va_solo_como_incoming_sin_respuesta_local() -> None:
    cliente, buzon = _cliente(con_chatwoot=True)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    resp = cliente.post(f"/api/asistente/conversaciones/{id_}/mensajes", json={"texto": "hola"})
    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["estado"] == "chatwoot"
    assert cuerpo["respuesta"]["texto"] == "" and cuerpo["respuesta"]["opciones"] == []
    # Solo entra el mensaje del visitante. No sale ninguna respuesta del bot (outgoing).
    assert buzon.enviados == [(id_, "incoming", "hola")]


def test_con_chatwoot_un_id_desconocido_da_404() -> None:
    cliente, _ = _cliente(con_chatwoot=True)
    resp = cliente.post("/api/asistente/conversaciones/no-existe/mensajes", json={"texto": "hola"})
    assert resp.status_code == 404


def test_configuracion_publica_expone_el_modo() -> None:
    con = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        ENTORNO="dev",
        CHATWOOT_URL="https://chat.ejemplo.test",
        CHATWOOT_INBOX_ID="inbox-1",
    )
    sin = Ajustes(_env_file=None, ENTORNO="dev")  # type: ignore[call-arg]
    assert _config_publica(con)["modo_asistente"] == "chatwoot"
    assert _config_publica(con)["chatwoot_activo"] is True
    assert _config_publica(sin)["modo_asistente"] == "local"
    assert _config_publica(sin)["chatwoot_activo"] is False
