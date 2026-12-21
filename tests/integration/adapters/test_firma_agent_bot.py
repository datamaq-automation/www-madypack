# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_firma_agent_bot.py
"""Firma de los webhooks del Agent Bot de Chatwoot 4.20.1 (T6b): HMAC sobre el cuerpo crudo."""

from __future__ import annotations

import hashlib
import hmac
import time

from src.adapters.asistente.gateways.chatwoot_http import verificar_firma_agent_bot

SECRETO = "secreto-del-agent-bot-de-prueba"


def _firmar(cuerpo: bytes, ts: str) -> str:
    mac = hmac.new(SECRETO.encode(), f"{ts}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def test_firma_valida_del_cuerpo_crudo() -> None:
    cuerpo = b'{"a": 1}'
    ts = str(int(time.time()))
    assert verificar_firma_agent_bot(cuerpo, ts, _firmar(cuerpo, ts), SECRETO, int(ts))


def test_cuerpo_alterado_o_firma_mala_no_pasa() -> None:
    cuerpo = b'{"a": 1}'
    ts = str(int(time.time()))
    firma = _firmar(cuerpo, ts)
    assert not verificar_firma_agent_bot(b'{"a": 2}', ts, firma, SECRETO, int(ts))
    assert not verificar_firma_agent_bot(cuerpo, ts, "sha256=00", SECRETO, int(ts))


def test_sin_secreto_timestamp_o_firma_no_pasa() -> None:
    cuerpo = b"{}"
    ts = str(int(time.time()))
    firma = _firmar(cuerpo, ts)
    assert not verificar_firma_agent_bot(cuerpo, ts, firma, "", int(ts))
    assert not verificar_firma_agent_bot(cuerpo, "", firma, SECRETO, int(ts))
    assert not verificar_firma_agent_bot(cuerpo, ts, "", SECRETO, int(ts))


def test_fuera_de_la_ventana_de_tiempo_no_pasa() -> None:
    cuerpo = b"{}"
    viejo = str(int(time.time()) - 3600)
    assert not verificar_firma_agent_bot(
        cuerpo, viejo, _firmar(cuerpo, viejo), SECRETO, int(time.time())
    )
