# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_whatsapp.py
"""GET /api/whatsapp redirige al enlace con el mensaje predefinido (fuente única en el backend)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from src.application.cotizaciones.mappers.mensajes import url_whatsapp
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo


def _ajustes(tmp_path: Path, **cambios: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
        "mail_habilitado": False,
    }
    return Ajustes(_env_file=None, **{**base, **cambios})  # type: ignore[call-arg]


def test_whatsapp_redirige_al_enlace_con_el_mensaje(tmp_path: Path) -> None:
    app = crear_app(_ajustes(tmp_path), reloj=RelojFijo())
    cliente = TestClient(app)

    respuesta = cliente.get("/api/whatsapp", follow_redirects=False)

    assert respuesta.status_code == 302
    assert respuesta.headers["location"] == url_whatsapp()
    assert respuesta.headers["location"].startswith(
        "https://api.whatsapp.com/send/?phone=541125794649"
    )
