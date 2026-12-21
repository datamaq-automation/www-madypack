# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_agent_bot_http.py
"""Application API del Agent Bot: URL, encabezado api_access_token y User-Agent propio (T6b)."""

from __future__ import annotations

import json
import logging
import urllib.request

import pytest
from src.adapters.asistente.gateways.agent_bot_http import AgentBotHttpGateway
from src.adapters.asistente.gateways.chatwoot_http import USER_AGENT


def test_responder_publica_outgoing_con_el_token_del_bot() -> None:
    capturado: list[urllib.request.Request] = []

    def transporte(req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        capturado.append(req)
        return 200, json.dumps({"id": 555}).encode()

    adaptador = AgentBotHttpGateway(
        "https://chat.ejemplo.test/", "9", "token-bot-de-prueba", transporte=transporte
    )
    assert adaptador.responder("cw-7", "Hola") == "555"
    req = capturado[0]
    assert req.full_url == "https://chat.ejemplo.test/api/v1/accounts/9/conversations/cw-7/messages"
    assert req.get_method() == "POST"
    assert req.get_header("Api_access_token") == "token-bot-de-prueba"
    assert req.get_header("User-agent") == USER_AGENT
    enviado = req.data if isinstance(req.data, bytes) else b"{}"
    assert json.loads(enviado) == {
        "content": "Hola",
        "message_type": "outgoing",
        "private": False,
    }


def test_responder_devuelve_none_si_falla_el_transporte() -> None:
    def roto(_req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        raise OSError("sin red")

    adaptador = AgentBotHttpGateway("https://chat.ejemplo.test", "9", "t", transporte=roto)
    assert adaptador.responder("cw-7", "Hola") is None


def test_leer_etiquetas_devuelve_las_labels_de_la_conversacion() -> None:
    cuerpo = json.dumps({"id": 5, "labels": ["derivado_whatsapp", "otra"]}).encode("utf-8")
    adaptador = AgentBotHttpGateway(
        "https://chat.test", "1", "tok", transporte=lambda _req, _t: (200, cuerpo)
    )
    assert adaptador.leer_etiquetas("5") == frozenset({"derivado_whatsapp", "otra"})


def test_leer_etiquetas_ante_un_error_devuelve_none() -> None:
    def caido(_req: urllib.request.Request, _t: float) -> tuple[int, bytes]:
        raise OSError("sin respuesta")

    adaptador = AgentBotHttpGateway("https://chat.test", "1", "tok", transporte=caido)
    assert adaptador.leer_etiquetas("5") is None


def test_el_codigo_http_de_chatwoot_queda_en_el_log(caplog: pytest.LogCaptureFixture) -> None:
    cuerpo = json.dumps({"id": 9, "labels": []}).encode("utf-8")
    adaptador = AgentBotHttpGateway(
        "https://chat.test", "1", "tok", transporte=lambda _req, _t: (201, cuerpo)
    )
    with caplog.at_level(logging.INFO, logger="asistente.agent_bot"):
        adaptador.leer_etiquetas("5")
    assert "chatwoot http=201 op=leer_etiquetas conversacion=5" in caplog.text
