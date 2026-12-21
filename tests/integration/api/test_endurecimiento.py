# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_endurecimiento.py
"""Endurecimiento de la API para producción (#3 de la tanda técnica)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.application.cotizaciones.use_cases.registrar_cotizacion import RegistrarCotizacionUseCase
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.dependencies.endurecimiento import MAX_CUERPO_BYTES
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo
from tests.unit.catalogo.vigente import MEDIDAS

FORMULARIO = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": MEDIDAS[0],
    "novedades": "",
    "web": "",
    "t": "5000",
}
JSON = {"Accept": "application/json"}


def _app(tmp_path: Path, entorno: str = "prod") -> FastAPI:
    ajustes = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno=entorno,  # type: ignore[arg-type]
        ruta_base_datos=tmp_path / "t.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
    )
    return crear_app(ajustes, reloj=RelojFijo())


@pytest.fixture
def cliente(tmp_path: Path) -> TestClient:
    return TestClient(_app(tmp_path))


def test_en_prod_no_hay_docs_redoc_ni_openapi(cliente: TestClient) -> None:
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(ruta).status_code == 404, ruta


def test_cuerpo_grande_con_content_length_responde_413(cliente: TestClient) -> None:
    datos = b"x" * (MAX_CUERPO_BYTES + 10)
    respuesta = cliente.post(
        "/api/cotizaciones",
        content=datos,
        headers={**JSON, "Content-Type": "application/octet-stream"},
    )
    assert respuesta.status_code == 413
    assert respuesta.json() == {"ok": False, "errores": ["cuerpo"]}


def test_cuerpo_chunked_que_excede_responde_413(cliente: TestClient) -> None:
    def trozos() -> Iterator[bytes]:
        for _ in range(MAX_CUERPO_BYTES // 1024 + 8):
            yield b"y" * 1024  # sin Content-Length: se corta al contar bytes

    respuesta = cliente.post(
        "/api/cotizaciones",
        content=trozos(),
        headers={**JSON, "Content-Type": "application/octet-stream"},
    )
    assert respuesta.status_code == 413


def test_content_length_invalido_responde_400(cliente: TestClient) -> None:
    respuesta = cliente.post(
        "/api/cotizaciones",
        content=b"x",
        headers={**JSON, "Content-Type": "application/octet-stream", "Content-Length": "abc"},
    )
    assert respuesta.status_code == 400


def test_demasiados_campos_responde_422(cliente: TestClient) -> None:
    datos: dict[str, Any] = {**FORMULARIO, **{f"extra{i}": "x" for i in range(80)}}
    respuesta = cliente.post(
        "/api/cotizaciones", files={k: (None, v) for k, v in datos.items()}, headers=JSON
    )
    assert respuesta.status_code == 422
    assert respuesta.json() == {"ok": False, "errores": ["campos"]}


def test_demasiados_campos_sin_json_redirige_con_error(cliente: TestClient) -> None:
    datos: dict[str, Any] = {**FORMULARIO, **{f"extra{i}": "x" for i in range(80)}}
    respuesta = cliente.post(
        "/api/cotizaciones",
        files={k: (None, v) for k, v in datos.items()},
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?error=campos#cotizar"


def test_el_backend_no_repite_las_cabeceras_del_borde(cliente: TestClient) -> None:
    # nosniff y Referrer-Policy las pone el vhost de Apache. Si el backend también las pusiera,
    # Apache y el backend las sumarían y salen repetidas (defecto visto en staging).
    respuesta = cliente.get("/api/health")
    assert "x-content-type-options" not in respuesta.headers
    assert "referrer-policy" not in respuesta.headers


def test_las_respuestas_con_datos_no_se_guardan_en_cache(cliente: TestClient) -> None:
    assert cliente.get("/api/health").headers["cache-control"] == "no-store"
    respuesta = cliente.post(
        "/api/cotizaciones", files={k: (None, v) for k, v in FORMULARIO.items()}, headers=JSON
    )
    assert respuesta.headers["cache-control"] == "no-store"


def test_error_interno_no_expone_la_traza(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def roto(self: RegistrarCotizacionUseCase, entrada: object) -> None:
        raise RuntimeError("detalle-interno-que-no-debe-salir")

    monkeypatch.setattr(RegistrarCotizacionUseCase, "execute", roto)
    cliente = TestClient(_app(tmp_path), raise_server_exceptions=False)
    respuesta = cliente.post(
        "/api/cotizaciones", files={k: (None, v) for k, v in FORMULARIO.items()}, headers=JSON
    )
    assert respuesta.status_code == 500
    assert respuesta.json() == {"ok": False}
    assert "detalle-interno" not in respuesta.text
    assert "Traceback" not in respuesta.text
