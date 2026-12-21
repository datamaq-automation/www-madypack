# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_resenas.py
"""GET /api/resenas: formato del contrato, lista vacía sin configuración y fallos sin romper."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from src.adapters.cotizaciones.gateways.resenas.google_places import (
    ResenasGooglePlacesGateway,
    SinResenasGateway,
)
from src.domain.cotizaciones.value_objects import Resena, Resenas
from src.infrastructure.fastapi.app import construir_fuente_resenas, crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo

VACIA: dict[str, Any] = {"promedio": None, "total": 0, "url": "", "resenas": []}


def _ajustes(tmp_path: Path, **extra: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "t.db",
        "ruta_frontend": tmp_path / "f",
        "mail_habilitado": False,
    }
    return Ajustes(_env_file=None, **{**base, **extra})  # type: ignore[call-arg]


def test_sin_configuracion_responde_200_con_la_lista_vacia(tmp_path: Path) -> None:
    cliente = TestClient(crear_app(_ajustes(tmp_path), reloj=RelojFijo()))
    respuesta = cliente.get("/api/resenas")
    assert respuesta.status_code == 200
    assert respuesta.json() == VACIA
    assert respuesta.headers["cache-control"] == "no-store"


def test_con_fuente_responde_el_formato_del_contrato(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    datos = Resenas(
        4.8, 37, "https://maps.google.com/?cid=1", (Resena("María G.", 5, "Bien", "ayer"),)
    )

    class Fuente:
        def obtener(self) -> Resenas:
            return datos

    monkeypatch.setattr(
        "src.infrastructure.fastapi.app.construir_fuente_resenas", lambda a: Fuente()
    )
    cliente = TestClient(crear_app(_ajustes(tmp_path), reloj=RelojFijo()))
    assert cliente.get("/api/resenas").json() == {
        "promedio": 4.8,
        "total": 37,
        "url": "https://maps.google.com/?cid=1",
        "resenas": [{"autor": "María G.", "estrellas": 5, "texto": "Bien", "fecha": "ayer"}],
    }


def test_si_la_fuente_falla_responde_200_vacia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class Rota:
        def obtener(self) -> Resenas:
            raise RuntimeError("boom")

    monkeypatch.setattr("src.infrastructure.fastapi.app.construir_fuente_resenas", lambda a: Rota())
    cliente = TestClient(crear_app(_ajustes(tmp_path), reloj=RelojFijo()))
    with caplog.at_level(logging.ERROR):
        respuesta = cliente.get("/api/resenas")
    assert respuesta.status_code == 200 and respuesta.json() == VACIA


def test_cableado_sin_variables_es_sin_resenas() -> None:
    assert isinstance(construir_fuente_resenas(_ajustes(Path("."))), SinResenasGateway)


def test_cableado_con_clave_y_lugar_usa_google_places() -> None:
    ajustes = _ajustes(
        Path("."),
        google_places_api_key="clave-de-prueba",
        google_place_id="ChIJ-lugar-ficticio_123",
    )
    assert isinstance(construir_fuente_resenas(ajustes), ResenasGooglePlacesGateway)


def test_lugar_invalido_cae_a_sin_resenas_sin_impedir_el_arranque() -> None:
    ajustes = _ajustes(Path("."), google_places_api_key="clave-de-prueba", google_place_id="../mal")
    assert isinstance(construir_fuente_resenas(ajustes), SinResenasGateway)


@pytest.mark.parametrize(
    "extra", [{"google_place_id": "ChIJ-lugar-ficticio_123"}, {"google_places_api_key": "k"}]
)
def test_clave_y_lugar_van_juntas(extra: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        _ajustes(Path("."), **extra)


def test_la_clave_no_aparece_en_la_representacion_de_los_ajustes() -> None:
    ajustes = _ajustes(
        Path("."),
        google_places_api_key="clave-que-no-debe-verse",
        google_place_id="ChIJ-lugar-ficticio_123",
    )
    assert "clave-que-no-debe-verse" not in repr(ajustes)
