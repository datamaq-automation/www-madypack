# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_despachador_en_hilos.py
"""DespachadorEnHilos (#179): los trabajos corren en hilos, la llamada vuelve enseguida y drenar
espera a que terminen."""

from __future__ import annotations

import threading
import time

from src.infrastructure.fastapi.dependencies.despachador import DespachadorEnHilos


def test_despachar_vuelve_antes_que_el_trabajo_y_drenar_espera() -> None:
    corridos: list[str] = []
    liberar = threading.Event()

    def trabajo() -> None:
        liberar.wait(timeout=5)
        corridos.append("hecho")

    despachador = DespachadorEnHilos(hilos=1)
    inicio = time.monotonic()
    despachador.despachar(trabajo)
    assert time.monotonic() - inicio < 0.5
    assert corridos == []
    liberar.set()
    despachador.drenar(timeout=5)
    assert corridos == ["hecho"]


def test_un_trabajo_que_falla_no_frena_a_los_demas() -> None:
    corridos: list[int] = []

    def roto() -> None:
        raise RuntimeError("simulado")

    despachador = DespachadorEnHilos(hilos=1)
    despachador.despachar(roto)
    despachador.despachar(lambda: corridos.append(1))
    despachador.drenar(timeout=5)
    assert corridos == [1]


def test_cerrar_espera_el_envio_en_curso_y_descarta_el_que_no_empezo() -> None:
    corridos: list[str] = []
    liberar = threading.Event()

    def primero() -> None:
        liberar.wait(timeout=5)
        corridos.append("primero")

    def segundo() -> None:
        corridos.append("segundo")

    despachador = DespachadorEnHilos(hilos=1)
    despachador.despachar(primero)
    despachador.despachar(segundo)
    inicio = time.monotonic()
    # El tope vence antes de que el primero termine: cerrar vuelve enseguida.
    despachador.cerrar(timeout=0.1)
    assert time.monotonic() - inicio < 1.0
    liberar.set()
    espera = time.monotonic() + 5
    while "primero" not in corridos and time.monotonic() < espera:
        time.sleep(0.05)
    time.sleep(0.2)
    # El que estaba en curso terminó; el que estaba en cola nunca corrió (queda pendiente).
    assert corridos == ["primero"]
