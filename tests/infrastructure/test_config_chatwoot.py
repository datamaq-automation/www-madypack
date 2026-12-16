# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas de fallback por defecto (Chatwoot interno, audio y filtro de logs) (#338)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from adapters.asistente.gateways.chatwoot_http import AdaptadorChatwootHttp
from infrastructure.composicion.asistente import _construir_chatwoot
from infrastructure.settings.config import Ajustes
from infrastructure.settings.logger import FiltroPollingAsistente


def _ajustes(tmp_path: Path, **extra: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
    }
    base.update(extra)
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_chatwoot_apagado_por_defecto_y_devuelve_none(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.asistente_websocket_habilitado is False
    assert ajustes.asistente_audio_modelo_ruta == ""
    assert ajustes.chatwoot_url == ""
    assert ajustes.chatwoot_inbox_id == ""
    assert ajustes.chatwoot_webhook_secret.get_secret_value() == ""
    assert _construir_chatwoot(ajustes) is None


def test_asistente_websocket_se_lee_del_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASISTENTE_WEBSOCKET_HABILITADO", "true")
    assert _ajustes(tmp_path).asistente_websocket_habilitado is True


def test_chatwoot_con_credenciales_incompletas_hace_fallback_a_interno(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, chatwoot_url="https://chat.ejemplo.test")
    assert _construir_chatwoot(ajustes) is None


def test_chatwoot_con_credenciales_construye_adaptador(tmp_path: Path) -> None:
    ajustes = _ajustes(
        tmp_path,
        chatwoot_url="https://chat.ejemplo.test",
        chatwoot_inbox_id="inbox-123",
        chatwoot_webhook_secret="sec-123",
    )
    canal = _construir_chatwoot(ajustes)
    assert isinstance(canal, AdaptadorChatwootHttp)


def test_filtro_polling_silencia_solo_get_mensajes_200() -> None:
    import logging

    filtro = FiltroPollingAsistente()
    ruido = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '127.0.0.1 - "GET /api/asistente/conversaciones/abc/mensajes?desde=0 HTTP/1.1" 200',
        (),
        None,
    )
    post = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '127.0.0.1 - "POST /api/asistente/conversaciones/abc/mensajes HTTP/1.1" 200',
        (),
        None,
    )
    assert filtro.filter(ruido) is False
    assert filtro.filter(post) is True
