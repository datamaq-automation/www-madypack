# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_medicion_turno.py
"""Duración de cada turno del Agent Bot en el registro (#538), con la ruta y la base reales."""

from __future__ import annotations

import logging
import re
import time
import urllib.request
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from src.infrastructure.composicion import asistente as composicion
from src.infrastructure.fastapi.dependencies import medicion_turno
from src.infrastructure.fastapi.dependencies.cotizador_asistente import CotizadorConFuentePrecios
from src.infrastructure.fastapi.routers.asistente import agent_bot

from tests.integration.api.test_asistente_agent_bot_dos_procesos import (
    PERSONA,
    _Mundo,
    _Proceso,
    _ruta,
    _visitante,
)
from tests.unit.catalogo.vigente import CATALOGO

TEXTO = "soy Ana, ana@ejemplo.test, 11 5555-0000"


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


@pytest.fixture
def proceso(tmp_path: Path, mundo: _Mundo) -> _Proceso:
    proceso = _Proceso(tmp_path / "a.sqlite", mundo)
    proceso.turnos = composicion.TurnosBotMedidosSQLite(tmp_path / "a.sqlite")
    return proceso


@pytest.fixture(autouse=True)
def _registro(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="asistente.agent_bot")


def _turnos(caplog: pytest.LogCaptureFixture) -> list[dict[str, str]]:
    lineas = [r.getMessage() for r in caplog.records if "agent bot: turno" in r.getMessage()]
    return [dict(re.findall(r"(\w+)=(\S+)", linea)) for linea in lineas]


def _precio_lento(*_a: object) -> Decimal:
    time.sleep(0.05)
    return Decimal(100)


def test_separa_las_llamadas_a_chatwoot_y_a_precios(
    mundo: _Mundo,
    proceso: _Proceso,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def red(_req: urllib.request.Request, _timeout: float) -> tuple[int, bytes]:
        time.sleep(0.03)
        return 200, b'{"id": 1}'

    monkeypatch.setattr(composicion, "_transporte_urllib", red)
    precios: Any = SimpleNamespace(precio_unitario=_precio_lento)
    c = next(iter(CATALOGO.combinaciones()))
    pedido = SimpleNamespace(
        cantidad=1000, medida=c.medida.texto, papel=c.papel, manija=c.manija, logo=c.logo
    )
    pedido_de_red = urllib.request.Request("http://chatwoot.test/")
    mundo.al_pensar = lambda: CotizadorConFuentePrecios(precios, CATALOGO).precio(pedido)
    mundo.al_publicar = lambda: [composicion._transporte_medido(pedido_de_red, 5) for _ in "ab"]
    assert _ruta(proceso)(_visitante(1)).json()["respondio"] is True
    (turno,) = _turnos(caplog)
    assert (turno["bien"], turno["motivo"], turno["lento"]) == ("si", "respondio", "no")
    assert (turno["chatwoot_llamadas"], turno["precios_llamadas"]) == ("2", "1")
    chatwoot, precio = int(turno["chatwoot_ms"]), int(turno["precios_ms"])
    assert chatwoot >= 60 and precio >= 50
    assert int(turno["total_ms"]) >= chatwoot + precio + int(turno["espera_ms"]) - 3  # redondeo


def test_mide_la_espera_y_el_pedido_de_reenvio(
    proceso: _Proceso, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent_bot, "ESPERA_TURNO_SEG", 0.2)
    assert proceso.turnos.tomar_conversacion("5", "otro")
    assert _ruta(proceso)(_visitante(1)).status_code == 429
    (turno,) = _turnos(caplog)
    assert (turno["bien"], turno["motivo"]) == ("no", "ocupado")
    assert int(turno["espera_ms"]) >= 150


def test_distingue_un_turno_lento_y_uno_con_error(
    mundo: _Mundo,
    proceso: _Proceso,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(medicion_turno, "LENTO_SEG", 0.05)

    def falla() -> None:
        time.sleep(0.06)
        raise RuntimeError("motor")

    mundo.al_pensar = falla
    enviar = _ruta(proceso)
    with pytest.raises(RuntimeError, match="motor"):
        enviar(_visitante(1))
    mundo.al_pensar, mundo.id_publicado = (lambda: None), None
    enviar(_visitante(2))
    error, sin_confirmar = _turnos(caplog)
    assert (error["bien"], error["motivo"], error["lento"]) == ("no", "excepcion", "si")
    assert (sin_confirmar["bien"], sin_confirmar["motivo"]) == ("no", "error_chatwoot")


def test_la_linea_no_lleva_datos_y_los_eventos_ajenos_no_se_miden(
    proceso: _Proceso, caplog: pytest.LogCaptureFixture
) -> None:
    enviar = _ruta(proceso)
    evento = {**_visitante(777001, TEXTO), "conversation": {"id": 888002}, "sender": {"id": 999003}}
    enviar(evento)
    enviar(PERSONA)
    (linea,) = [r.getMessage() for r in caplog.records if "agent bot: turno" in r.getMessage()]
    for dato in ("Ana", "ejemplo.test", "5555", "777001", "888002", "999003", "testclient"):
        assert dato not in linea
    assert set(_turnos(caplog)[0]) == {
        "bien", "motivo", "lento", "total_ms", "espera_ms", "chatwoot_ms", "chatwoot_llamadas",
        "precios_ms", "precios_llamadas",
    }  # fmt: skip


@pytest.mark.parametrize("metodo", ["sumar", "registrar"])
def test_un_error_al_medir_no_afecta_la_respuesta(
    metodo: str, mundo: _Mundo, proceso: _Proceso, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(*_a: object) -> None:
        raise RuntimeError("medición")

    monkeypatch.setattr(medicion_turno.Medicion, metodo, falla)
    respuesta = _ruta(proceso)(_visitante(1))
    assert (respuesta.status_code, respuesta.json()["respondio"]) == (200, True)
    assert len(mundo.enviados) == 1
