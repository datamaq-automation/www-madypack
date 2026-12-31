# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_fila.py
"""Cuánto espera un mensaje al anterior de su conversación y qué recibe Chatwoot (#538)."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from src.adapters.asistente.controllers.metricas import ContadoresController
from src.infrastructure.fastapi.routers.asistente import agent_bot
from src.infrastructure.sqlite.repositories.chatwoot import ContadoresSQLite

from tests.integration.api.test_asistente_agent_bot_dos_procesos import (
    PERSONA,
    _app,
    _firmado,
    _Mundo,
    _Proceso,
    _ruta,
    _visitante,
)

CORTE_CHATWOOT_SEG = 5  # WEBHOOK_TIMEOUT por defecto, Chatwoot 4.20.1


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


@pytest.fixture
def procesos(tmp_path: Path, mundo: _Mundo) -> tuple[_Proceso, _Proceso]:
    return _Proceso(tmp_path / "a.sqlite", mundo), _Proceso(tmp_path / "a.sqlite", mundo)


class _Traba:
    """Deja al motor pensando hasta `seguir`. `pensando` avisa que empezó."""

    def __init__(self) -> None:
        self.pensando, self.seguir = threading.Event(), threading.Event()

    def __call__(self) -> None:
        self.pensando.set()
        assert self.seguir.wait(10)


@pytest.fixture
def traba(mundo: _Mundo) -> Iterator[_Traba]:
    traba = _Traba()
    mundo.al_pensar = traba
    yield traba
    traba.seguir.set()


def test_la_espera_es_una_sola_entre_la_fila_del_proceso_y_el_otro_proceso(
    mundo: _Mundo, procesos: tuple[_Proceso, _Proceso]
) -> None:
    """El otro proceso no suelta la conversación. Dos mensajes llegan juntos al mismo proceso: uno
    espera en la base y el otro en la fila. Los dos reciben el 429 antes del corte de Chatwoot."""
    uno, otro = procesos
    assert otro.turnos.tomar_conversacion("5", "otro")
    enviar = _ruta(uno)

    def medir(id_: int) -> tuple[int, float]:
        inicio = time.monotonic()
        return enviar(_visitante(id_)).status_code, time.monotonic() - inicio

    with ThreadPoolExecutor(2) as hilos:
        resultados = list(hilos.map(medir, (1, 2)))
    assert [estado for estado, _ in resultados] == [429, 429]
    assert max(demora for _, demora in resultados) < CORTE_CHATWOOT_SEG - 1
    otro.turnos.soltar_conversacion("5", "otro")
    assert [enviar(_visitante(i)).json()["respondio"] for i in (1, 2)] == [True, True]


def test_un_turno_largo_en_el_mismo_proceso_no_deja_al_siguiente_sin_reenvio(
    mundo: _Mundo,
    procesos: tuple[_Proceso, _Proceso],
    traba: _Traba,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent_bot, "ESPERA_TURNO_SEG", 0.2)
    enviar = _ruta(procesos[0])
    with ThreadPoolExecutor(1) as hilos:
        primero = hilos.submit(enviar, _visitante(1, "primero"))
        try:
            assert traba.pensando.wait(10)
            assert enviar(_visitante(2, "segundo")).status_code == 429
            assert enviar(PERSONA).status_code == 200, "una persona calla al bot sin esperar"
        finally:
            traba.seguir.set()
        assert primero.result(10).status_code == 200
    assert mundo.recibidos == ["primero"]


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [
        ({"event": "conversation_updated"}, "ignorado_evento"),
        ({"message_type": "outgoing", "sender": {"type": "agent_bot"}}, "ignorado_outgoing"),
        ({"content": ""}, "sin_texto"),
    ],
)
def test_los_eventos_que_el_bot_ignora_no_hacen_fila(
    cambio: dict[str, Any],
    motivo: str,
    procesos: tuple[_Proceso, _Proceso],
    traba: _Traba,
    tmp_path: Path,
) -> None:
    contadores = ContadoresController(ContadoresSQLite(tmp_path / "a.sqlite"))
    enviar = _ruta(procesos[0], contadores)
    with ThreadPoolExecutor(1) as hilos:
        primero = hilos.submit(enviar, _visitante(1))
        try:
            assert traba.pensando.wait(10)
            inicio = time.monotonic()
            assert enviar({**_visitante(2), **cambio}).status_code == 200
            assert time.monotonic() - inicio < 1
        finally:
            traba.seguir.set()
        assert primero.result(10).json()["respondio"] is True
    assert contadores.snapshot()["ignorados_por_motivo"] == {motivo: 1}


async def _pedir(
    app: FastAPI, ruta: str, evento: dict[str, Any] | None = None
) -> tuple[int, float]:
    """(estado, segundos hasta que sale la respuesta). `TestClient` espera también lo que la ruta
    hace después de responder; Chatwoot no."""
    cuerpo, cabeceras = (b"", {}) if evento is None else _firmado(evento)
    scope = {
        "type": "http",
        "method": "GET" if evento is None else "POST",
        "path": ruta,
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in cabeceras.items()],
    }
    respuesta: asyncio.Future[int] = asyncio.get_running_loop().create_future()

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": cuerpo, "more_body": False}

    estado = 0

    async def send(mensaje: Any) -> None:
        nonlocal estado
        estado = mensaje.get("status", estado)
        if mensaje["type"] == "http.response.body" and not respuesta.done():
            respuesta.set_result(estado)

    inicio = time.monotonic()
    tarea = asyncio.create_task(app(scope, receive, send))
    PENDIENTES.append(tarea)
    return await asyncio.wait_for(respuesta, 10), time.monotonic() - inicio


PENDIENTES: list[asyncio.Task[None]] = []


def test_con_la_base_tomada_el_429_sale_a_tiempo_y_las_demas_rutas_contestan(
    procesos: tuple[_Proceso, _Proceso],
    traba: _Traba,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent_bot, "ESPERA_TURNO_SEG", 0.3)
    contadores = ContadoresController(ContadoresSQLite(tmp_path / "a.sqlite"))
    app = _app(procesos[0], contadores)

    @app.get("/otra")
    async def otra() -> None: ...

    async def prueba() -> None:
        primero = asyncio.create_task(_pedir(app, "/agent-bot", _visitante(1)))
        assert await asyncio.to_thread(traba.pensando.wait, 10)
        otro_proceso = sqlite3.connect(tmp_path / "a.sqlite", isolation_level=None)
        otro_proceso.execute("BEGIN IMMEDIATE")
        try:
            segundo = asyncio.create_task(_pedir(app, "/agent-bot", _visitante(2)))
            ignorado = asyncio.create_task(
                _pedir(app, "/agent-bot", {**_visitante(3), "event": "conversation_updated"})
            )
            demoras = []
            for _ in range(20):  # 1 s: la fila vence en el medio
                demoras.append((await _pedir(app, "/otra"))[1])
                await asyncio.sleep(0.05)
            assert max(demoras) < 0.5, "la base tomada frenó a las demás rutas"
            estado, demora = await segundo
            assert estado == 429 and 0.3 <= demora < 0.8
            estado, demora = await ignorado
            assert estado == 200 and demora < 0.3
        finally:
            otro_proceso.execute("ROLLBACK")
            otro_proceso.close()
            traba.seguir.set()
        assert (await primero)[0] == 200
        await asyncio.gather(*PENDIENTES)

    PENDIENTES.clear()
    asyncio.run(prueba())
    assert contadores.snapshot()["ignorados_por_motivo"] == {"ocupado": 1, "ignorado_evento": 1}
