# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_agent_bot_http.py
"""Application API del Agent Bot: URL, encabezado api_access_token y User-Agent propio (T6b)."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


@pytest.mark.parametrize(
    ("detalle", "esperado"),
    [
        ({"status": "open", "meta": {"assignee_type": "User"}}, True),
        ({"status": "open", "meta": {"assignee_type": "AgentBot"}}, False),
        ({"status": "pending", "meta": {"assignee_type": "User"}}, False),
        ({"status": "open", "meta": {}}, False),
        ({"labels": []}, None),
    ],
)
def test_tiene_persona_sale_del_detalle_de_la_conversacion(
    detalle: dict[str, object], esperado: bool | None
) -> None:
    adaptador = AgentBotHttpGateway(
        "https://chat.ejemplo.test",
        "9",
        "token-bot-de-prueba",
        transporte=lambda _r, _t: (200, json.dumps(detalle).encode()),
    )
    assert adaptador.tiene_persona("cw-7", 1.0) is esperado


def test_una_lectura_lenta_de_la_asignacion_se_corta_en_su_limite() -> None:
    soltar = threading.Event()

    class _Lento(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            soltar.wait(5)

    with ThreadingHTTPServer(("127.0.0.1", 0), _Lento) as servidor:
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        adaptador = AgentBotHttpGateway(
            f"http://127.0.0.1:{servidor.server_port}", "9", "token-bot-de-prueba"
        )
        desde = time.monotonic()
        leida = adaptador.tiene_persona("cw-7", 0.2)
        tardo = time.monotonic() - desde
        soltar.set()
        servidor.shutdown()
    assert leida is None and tardo < 2.0


def test_el_codigo_http_de_chatwoot_queda_en_el_log(caplog: pytest.LogCaptureFixture) -> None:
    cuerpo = json.dumps({"id": 9, "labels": []}).encode("utf-8")
    adaptador = AgentBotHttpGateway(
        "https://chat.test", "1", "tok", transporte=lambda _req, _t: (201, cuerpo)
    )
    with caplog.at_level(logging.INFO, logger="asistente.agent_bot"):
        adaptador.leer_etiquetas("5")
    assert "chatwoot http=201 op=leer_etiquetas conversacion=5" in caplog.text


def _etiquetar(etiqueta: str, detalle: bytes | None) -> list[list[str]]:
    """Etiqueta una conversación cuyo detalle es `detalle` (None: no responde). Lo que se mandó."""
    mandadas: list[list[str]] = []

    def chatwoot(req: urllib.request.Request, _t: float) -> tuple[int, bytes]:
        if req.get_method() == "GET":
            if detalle is None:
                raise OSError("sin respuesta")
            return 200, detalle
        assert req.full_url == "https://chat.test/api/v1/accounts/1/conversations/5/labels"
        assert isinstance(req.data, bytes)
        mandadas.append(json.loads(req.data)["labels"])
        return 200, b"{}"

    AgentBotHttpGateway("https://chat.test", "1", "tok", transporte=chatwoot).etiquetar(
        "5", etiqueta
    )
    return mandadas


def test_etiquetar_conserva_las_etiquetas_que_ya_tenia() -> None:
    detalle = json.dumps({"labels": ["urgente", "atiende_agente"]}).encode()
    assert _etiquetar("derivado_whatsapp", detalle) == [
        ["atiende_agente", "derivado_whatsapp", "urgente"]
    ]
    assert _etiquetar("derivado_whatsapp", b'{"labels": []}') == [["derivado_whatsapp"]]


def test_etiquetar_no_manda_nada_si_ya_la_tiene() -> None:
    assert _etiquetar("atiende_agente", b'{"labels": ["atiende_agente", "urgente"]}') == []


@pytest.mark.parametrize("detalle", [None, b"{}", b'{"labels": null}', b"no es json"])
def test_etiquetar_no_borra_nada_si_no_puede_leer_las_que_tiene(
    detalle: bytes | None, caplog: pytest.LogCaptureFixture
) -> None:
    assert _etiquetar("atiende_agente", detalle) == []
    assert "conversación 5 sin la etiqueta atiende_agente" in caplog.text
