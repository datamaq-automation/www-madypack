# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas unitarias del adaptador HTTP de Chatwoot y verificación HMAC de webhook."""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.request

from adapters.asistente.gateways.chatwoot_http import (
    AdaptadorChatwootHttp,
    verificar_firma_webhook,
)


def test_verificar_firma_webhook_en_tiempo_constante() -> None:
    secreto = "secreto-webhook-test"
    cuerpo = b'{"event":"message_created"}'
    firma = hmac.new(secreto.encode("utf-8"), cuerpo, hashlib.sha256).hexdigest()

    assert verificar_firma_webhook(cuerpo, firma, secreto) is True
    assert verificar_firma_webhook(cuerpo, f"sha256={firma}", secreto) is True
    assert verificar_firma_webhook(cuerpo, "0" * 64, secreto) is False
    assert verificar_firma_webhook(cuerpo, "", secreto) is False
    assert verificar_firma_webhook(cuerpo, firma, "") is False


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

    adaptador = AdaptadorChatwootHttp(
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
