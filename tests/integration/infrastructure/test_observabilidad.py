# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_observabilidad.py
"""Pruebas de observabilidad: request_id, propagación a hilos, tiempos y contención (#206, #211)."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.infrastructure.fastapi.dependencies.despachador import DespachadorEnHilos
from src.infrastructure.fastapi.dependencies.endurecimiento import RequestIdMiddleware
from src.infrastructure.settings.logger import REQUEST_ID, FiltroRequestId
from src.infrastructure.sqlite.models.utiles import _con_reintento_si_bloqueada


def test_request_id_se_propaga_al_despachador_en_hilos() -> None:
    capturado: list[str] = []
    despachador = DespachadorEnHilos(hilos=1)
    token = REQUEST_ID.set("req-abc-123")
    try:
        despachador.despachar(lambda: capturado.append(REQUEST_ID.get()))
        despachador.drenar(timeout=2.0)
    finally:
        REQUEST_ID.reset(token)
        despachador.cerrar(timeout=1.0)
    assert capturado == ["req-abc-123"]


def test_filtro_request_id_inyecta_atributo_en_record() -> None:
    filtro = FiltroRequestId()
    registro = logging.LogRecord("cotizaciones", logging.INFO, __file__, 1, "hola", (), None)
    token = REQUEST_ID.set("req-xyz")
    try:
        assert filtro.filter(registro) is True
    finally:
        REQUEST_ID.reset(token)
    assert getattr(registro, "request_id", None) == "req-xyz"


def test_middleware_request_id_propaga_o_genera_y_limpia() -> None:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/ping")
    def ping() -> dict[str, str]:
        return {"id": REQUEST_ID.get()}

    cliente = TestClient(app)
    r1 = cliente.get("/ping", headers={"x-request-id": "traza-externa-1"})
    assert r1.headers["x-request-id"] == "traza-externa-1"
    assert r1.json()["id"] == "traza-externa-1"
    assert REQUEST_ID.get() == "-"

    r2 = cliente.get("/ping")
    assert len(r2.headers["x-request-id"]) == 12
    assert REQUEST_ID.get() == "-"


def test_reintento_sqlite_bloqueada_loguea_warning(caplog: object, monkeypatch: object) -> None:
    import pytest

    assert isinstance(caplog, pytest.LogCaptureFixture)
    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr("src.infrastructure.sqlite.models.utiles.time.sleep", lambda _s: None)
    intentos = 0

    @_con_reintento_si_bloqueada
    def operar() -> str:
        nonlocal intentos
        intentos += 1
        if intentos == 1:
            raise sqlite3.OperationalError("database is locked")
        return "ok"

    with caplog.at_level(logging.WARNING, logger="cotizaciones"):
        assert operar() == "ok"

    assert any("sqlite bloqueada en operar" in r.message for r in caplog.records)
