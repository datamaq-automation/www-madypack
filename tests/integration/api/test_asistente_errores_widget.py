# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_errores_widget.py
"""Reporte de errores del widget (T8d): solo tipo, versión y marca de tiempo, con límite."""

from __future__ import annotations

import logging
from collections.abc import Callable

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from src.infrastructure.fastapi.routers.asistente.errores_widget import (
    MAXIMO_POR_VENTANA,
    registrar_ruta_errores,
)


def _cliente(reloj: Callable[[], float] | None = None) -> TestClient:
    router = APIRouter(prefix="/api/asistente")
    if reloj is None:
        registrar_ruta_errores(router)
    else:
        registrar_ruta_errores(router, reloj=reloj)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_reporte_valido_se_acepta_y_se_registra_sin_datos(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="asistente.widget")
    cliente = _cliente()
    r = cliente.post(
        "/api/asistente/errores",
        json={"tipo": "envio_fallido", "version": "abc123", "ts": 1765900000000},
    )
    assert r.status_code == 202
    assert "asistente widget error tipo=envio_fallido version=abc123" in caplog.text
    assert "1765900000000" not in caplog.text


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"tipo": "otro", "version": "v", "ts": 1},
        {"tipo": "envio_fallido", "version": "v", "ts": 1, "texto": "necesito cotizar"},
        {"tipo": "envio_fallido", "version": "v", "ts": 1, "conversacion": "123"},
        {"tipo": "envio_fallido", "version": "", "ts": 1},
        {"tipo": "envio_fallido", "version": "v", "ts": -1},
    ],
)
def test_campos_extra_o_invalidos_se_rechazan(cuerpo: dict[str, object]) -> None:
    assert _cliente().post("/api/asistente/errores", json=cuerpo).status_code == 422


def test_el_limite_de_frecuencia_del_servidor_responde_429() -> None:
    instante = [0.0]
    cliente = _cliente(reloj=lambda: instante[0])
    cuerpo = {"tipo": "websocket_caido", "version": "v", "ts": 1}
    for _ in range(MAXIMO_POR_VENTANA):
        assert cliente.post("/api/asistente/errores", json=cuerpo).status_code == 202
    assert cliente.post("/api/asistente/errores", json=cuerpo).status_code == 429
    instante[0] = 61.0  # pasó la ventana: vuelve a aceptar
    assert cliente.post("/api/asistente/errores", json=cuerpo).status_code == 202
