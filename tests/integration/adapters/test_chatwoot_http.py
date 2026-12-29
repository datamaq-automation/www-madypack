# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_chatwoot_http.py
"""Pruebas unitarias del adaptador HTTP de Chatwoot y verificación del token de webhook."""

from __future__ import annotations

import json
import urllib.request

import pytest
from src.adapters.asistente.gateways.chatwoot_http import (
    USER_AGENT,
    ChatwootHttpGateway,
    verificar_token_webhook,
)


def test_verificar_token_webhook_compara_el_secreto() -> None:
    secreto = "token-largo-de-prueba-0123456789"

    assert verificar_token_webhook(secreto, secreto) is True
    assert verificar_token_webhook("otro-token", secreto) is False
    assert verificar_token_webhook("", secreto) is False
    # Secreto vacío: nunca se acepta, ni con token vacío.
    assert verificar_token_webhook("", "") is False
    assert verificar_token_webhook("x", "") is False


def test_adaptador_http_crea_contacto_anonimo_conversacion_y_mensajes() -> None:
    llamadas: list[tuple[str, dict[str, object]]] = []

    def transporte_falso(req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        assert isinstance(req.data, bytes)
        cuerpo = json.loads(req.data.decode("utf-8"))
        llamadas.append((req.full_url, cuerpo))
        if req.full_url.endswith("/contacts"):
            return 200, json.dumps({"source_id": "src-anon-1"}).encode("utf-8")
        if req.full_url.endswith("/conversations"):
            return 200, json.dumps({"id": 77}).encode("utf-8")
        return 200, json.dumps({"id": 900}).encode("utf-8")

    adaptador = ChatwootHttpGateway(
        "https://chat.ejemplo.test/",
        "inbox-123",
        transporte=transporte_falso,
    )
    remota = adaptador.iniciar_conversacion("sesion-1")
    assert remota == "77"
    adaptador.enviar_mensaje("sesion-1", "Hola", tipo="incoming")

    assert llamadas[0][0] == "https://chat.ejemplo.test/public/api/v1/inboxes/inbox-123/contacts"
    assert llamadas[0][1] == {"identifier": "sesion-1", "name": "Visitante"}
    assert "email" not in llamadas[0][1]
    assert (
        llamadas[1][0]
        == "https://chat.ejemplo.test/public/api/v1/inboxes/inbox-123/contacts/src-anon-1/conversations"
    )
    assert (
        llamadas[2][0]
        == "https://chat.ejemplo.test/public/api/v1/inboxes/inbox-123/contacts/src-anon-1/conversations/77/messages"
    )
    assert llamadas[2][1]["content"] == "Hola"

    assert adaptador.registrar_mensaje_operador("77", "Te ayudo", mensaje_id="m1") == "sesion-1"
    assert adaptador.registrar_mensaje_operador("77", "Te ayudo", mensaje_id="m1") is None
    mensajes, cursor = adaptador.mensajes_operador("sesion-1", desde=0)
    assert len(mensajes) == 1 and mensajes[0].contenido == "Te ayudo" and cursor == 1
    assert adaptador.mensajes_operador("sesion-1", desde=cursor) == ([], 1)


def test_requests_del_adaptador_mandan_user_agent_propio() -> None:
    """Cloudflare bloquea «Python-urllib/3.x» con 403 (error 1010) en chat.madypack.com.ar.

    Todas las requests salientes del adaptador, JSON y subida de audio, llevan un User-Agent propio.
    """
    cabeceras: list[dict[str, str]] = []

    def transporte_falso(req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        cabeceras.append({k.lower(): v for k, v in req.header_items()})
        if req.full_url.endswith("/contacts"):
            return 200, json.dumps({"source_id": "src-1"}).encode("utf-8")
        if req.full_url.endswith("/conversations"):
            return 200, json.dumps({"id": 5}).encode("utf-8")
        return 200, json.dumps({"id": 1}).encode("utf-8")

    adaptador = ChatwootHttpGateway(
        "https://chat.ejemplo.test", "inbox-1", transporte=transporte_falso
    )
    adaptador.iniciar_conversacion("sesion-ua")
    adaptador.enviar_mensaje("sesion-ua", "Hola")
    adaptador.enviar_audio("sesion-ua", b"RIFFfake")

    assert len(cabeceras) == 4
    for h in cabeceras:
        assert h["user-agent"] == USER_AGENT
        assert not h["user-agent"].startswith("Python-urllib")
        assert h["accept"] == "application/json"


@pytest.mark.parametrize(
    ("fallan", "entregado"), [(set(), True), ({"contacts"}, True), ({"messages"}, True)]
)
def test_un_fallo_aislado_se_reintenta_y_el_mensaje_llega(
    fallan: set[str], entregado: bool
) -> None:
    adaptador, llamadas = _con_fallos(dict.fromkeys(fallan, 1))
    assert adaptador.enviar_mensaje("s1", "Hola") is entregado
    assert llamadas[-1] == "messages"


@pytest.mark.parametrize("paso", ["contacts", "conversations", "messages"])
def test_si_chatwoot_sigue_fallando_el_envio_devuelve_falso(paso: str) -> None:
    adaptador, _ = _con_fallos({paso: 99})
    assert adaptador.enviar_mensaje("s1", "Hola") is False
    assert adaptador.enviar_audio("s1", b"RIFFfake") is False


def _con_fallos(fallos: dict[str, int]) -> tuple[ChatwootHttpGateway, list[str]]:
    """Las primeras `fallos[paso]` llamadas a ese paso lanzan OSError."""
    llamadas: list[str] = []

    def transporte(req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        paso = req.full_url.rsplit("/", 1)[-1]
        llamadas.append(paso)
        if fallos.get(paso, 0) > 0:
            fallos[paso] -= 1
            raise OSError("sin red")
        return 200, json.dumps({"source_id": "src-1", "id": 5}).encode("utf-8")

    adaptador = ChatwootHttpGateway("https://chat.ejemplo.test", "i1", transporte=transporte)
    return adaptador, llamadas
