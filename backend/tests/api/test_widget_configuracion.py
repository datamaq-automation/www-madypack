# SPDX-License-Identifier: AGPL-3.0-or-later
"""/api/configuracion: el widget solo aparece en modo asistido con URL y token, y el token nunca."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from cotizaciones.infrastructure.app import crear_app
from cotizaciones.infrastructure.config import Ajustes
from tests.application.fakes import RelojFijo

URL = "https://chat.ejemplo.test"
TOKEN = "tokenDePruebaAbc123"


def _cliente(tmp_path: Path, **cambios: Any) -> TestClient:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "frontend",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
        "mail_habilitado": False,
    }
    ajustes = Ajustes(_env_file=None, **{**base, **cambios})  # type: ignore[call-arg]
    return TestClient(crear_app(ajustes, reloj=RelojFijo()))


def test_asistido_con_url_y_token_expone_solo_la_url(tmp_path: Path) -> None:
    cliente = _cliente(
        tmp_path,
        is_cta_asistido=True,
        chatwoot_url=URL,
        chatwoot_token=SecretStr(TOKEN),
    )
    respuesta = cliente.get("/api/configuracion")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"widget": {"url": URL}}
    assert TOKEN not in respuesta.text


def test_asistido_sin_url_no_expone_widget_y_avisa(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        cliente = _cliente(tmp_path, is_cta_asistido=True, chatwoot_token=SecretStr(TOKEN))
    assert cliente.get("/api/configuracion").json() == {"widget": None}
    assert "CHATWOOT_URL está vacío" in caplog.text


def test_directo_no_expone_nada_del_widget_aunque_haya_url_y_token(tmp_path: Path) -> None:
    cliente = _cliente(
        tmp_path,
        is_cta_asistido=False,
        chatwoot_url=URL,
        chatwoot_token=SecretStr(TOKEN),
    )
    respuesta = cliente.get("/api/configuracion")
    assert respuesta.json() == {"widget": None}
    assert TOKEN not in respuesta.text and URL not in respuesta.text


@pytest.mark.parametrize("url", ["http://chat.ejemplo.test", "https://u:p@chat.ejemplo.test"])
def test_una_url_insegura_hace_fallar_el_arranque(tmp_path: Path, url: str) -> None:
    with pytest.raises(ValueError, match="CHATWOOT_URL"):
        _cliente(tmp_path, chatwoot_url=url)
