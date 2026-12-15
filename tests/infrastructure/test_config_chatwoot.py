# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas de CHATWOOT_HABILITADO (interno vs Chatwoot API) en Ajustes y composición."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from adapters.asistente.gateways.chatwoot_http import AdaptadorChatwootHttp
from infrastructure.composicion.asistente import _construir_chatwoot
from infrastructure.settings.config import Ajustes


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
    assert ajustes.chatwoot_habilitado is False
    assert ajustes.asistente_websocket_habilitado is False
    assert ajustes.chatwoot_inbox_id == ""
    assert ajustes.chatwoot_webhook_secret.get_secret_value() == ""
    assert _construir_chatwoot(ajustes) is None


def test_asistente_websocket_se_lee_del_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASISTENTE_WEBSOCKET_HABILITADO", "true")
    assert _ajustes(tmp_path).asistente_websocket_habilitado is True


def test_chatwoot_habilitado_sin_credenciales_hace_fallback_a_interno(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, chatwoot_habilitado=True, chatwoot_url="https://chat.ejemplo.test")
    assert _construir_chatwoot(ajustes) is None


def test_chatwoot_habilitado_con_credenciales_construye_adaptador(tmp_path: Path) -> None:
    ajustes = _ajustes(
        tmp_path,
        chatwoot_habilitado=True,
        chatwoot_url="https://chat.ejemplo.test",
        chatwoot_inbox_id="inbox-123",
        chatwoot_webhook_secret="sec-123",
    )
    canal = _construir_chatwoot(ajustes)
    assert isinstance(canal, AdaptadorChatwootHttp)
