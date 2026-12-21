# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_turnstile.py
"""Turnstile (siteverify) simulado: veredictos, lo que se envía y que no se filtre el secreto."""

from __future__ import annotations

import io
import json
import logging
import urllib.error
import urllib.parse
from email.message import Message
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.verificacion.turnstile import (
    MAX_TOKEN,
    TurnstileHttpGateway,
)

SECRETO = "secreto-de-prueba-que-no-debe-verse"
TOKEN = "token-ficticio-0123456789"


class _Respuesta(io.BytesIO):
    def __enter__(self) -> _Respuesta:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class _Abrir:
    def __init__(
        self, cuerpo: object = None, error: Exception | None = None, crudo: bytes = b""
    ) -> None:
        self.cuerpo, self.error, self.crudo = cuerpo, error, crudo
        self.pedidos: list[tuple[Any, float]] = []

    def __call__(self, pedido: Any, timeout: float) -> _Respuesta:
        self.pedidos.append((pedido, timeout))
        if self.error:
            raise self.error
        return _Respuesta(self.crudo or json.dumps(self.cuerpo).encode())


def _verificador(abrir: _Abrir) -> TurnstileHttpGateway:
    return TurnstileHttpGateway(SECRETO, timeout=1.5, abrir=abrir)


def test_envia_secreto_token_e_ip_por_post_con_timeout_corto() -> None:
    abrir = _Abrir({"success": True})
    assert _verificador(abrir).verificar(TOKEN, "203.0.113.7") == "valido"
    pedido, timeout = abrir.pedidos[0]
    assert pedido.full_url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert pedido.get_method() == "POST" and timeout == 1.5
    assert urllib.parse.parse_qs(pedido.data.decode()) == {
        "secret": [SECRETO],
        "response": [TOKEN],
        "remoteip": ["203.0.113.7"],
    }
    assert SECRETO not in pedido.full_url


def test_sin_ip_no_envia_remoteip() -> None:
    abrir = _Abrir({"success": True})
    _verificador(abrir).verificar(TOKEN, "")
    assert "remoteip" not in urllib.parse.parse_qs(abrir.pedidos[0][0].data.decode())


@pytest.mark.parametrize(
    "codigos", [["invalid-input-response"], ["timeout-or-duplicate"], ["bad-request"], []]
)
def test_token_rechazado_por_cloudflare_es_invalido(codigos: list[str]) -> None:
    abrir = _Abrir({"success": False, "error-codes": codigos})
    assert _verificador(abrir).verificar(TOKEN, "203.0.113.7") == "invalido"


@pytest.mark.parametrize(
    "codigo", ["internal-error", "invalid-input-secret", "missing-input-secret"]
)
def test_errores_de_cloudflare_o_de_configuracion_no_deciden(codigo: str) -> None:
    abrir = _Abrir({"success": False, "error-codes": [codigo]})
    assert _verificador(abrir).verificar(TOKEN, "203.0.113.7") == "no_disponible"


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError(),
        urllib.error.URLError("sin red"),
        urllib.error.HTTPError("https://x", 503, "caído", Message(), None),
        urllib.error.HTTPError("https://x", 400, "mala", Message(), None),
    ],
)
def test_timeout_red_y_http_de_error_no_deciden(error: Exception) -> None:
    assert _verificador(_Abrir(error=error)).verificar(TOKEN, "203.0.113.7") == "no_disponible"


@pytest.mark.parametrize("cuerpo", [["lista"], "texto", {"otra": "cosa"}, {"success": "true"}])
def test_respuesta_con_forma_inesperada_no_decide(cuerpo: object) -> None:
    assert _verificador(_Abrir(cuerpo)).verificar(TOKEN, "203.0.113.7") == "no_disponible"


def test_respuesta_que_no_es_json_no_decide() -> None:
    assert _verificador(_Abrir(crudo=b"<html>")).verificar(TOKEN, "1.2.3.4") == "no_disponible"


@pytest.mark.parametrize("token", ["", "x" * (MAX_TOKEN + 1)])
def test_token_vacio_o_enorme_es_invalido_sin_llamar_a_cloudflare(token: str) -> None:
    abrir = _Abrir({"success": True})
    assert _verificador(abrir).verificar(token, "203.0.113.7") == "invalido"
    assert abrir.pedidos == []


def test_ni_el_secreto_ni_el_token_llegan_al_log(caplog: pytest.LogCaptureFixture) -> None:
    error = urllib.error.HTTPError(f"https://x/{SECRETO}/{TOKEN}", 500, SECRETO, Message(), None)
    with caplog.at_level(logging.DEBUG):
        _verificador(_Abrir(error=error)).verificar(TOKEN, "203.0.113.7")
        _verificador(_Abrir({"success": False, "error-codes": ["internal-error"]})).verificar(
            TOKEN, "203.0.113.7"
        )
    assert SECRETO not in caplog.text and TOKEN not in caplog.text
