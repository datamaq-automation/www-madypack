# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/trabajos.py
"""Trabajo bloqueante (red, imagen, audio) fuera del bucle de eventos.

Una ruta `async` que llama directo a algo lento frena todo el proceso. Acá corre en un hilo, con un
tope de trabajos a la vez para no agotar los hilos que usan las demás rutas. Los que comparten
`clave` (una conversación) van de a uno y en orden de llegada.

El turno vale dentro de un proceso: con varios workers, cada uno ordena lo que recibe.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import TypeVar

from starlette.concurrency import run_in_threadpool

# Llamadas a Chatwoot: casi todo el tiempo esperan la red.
MAXIMO_RED = 8
# Imagen y audio: usan procesador; más a la vez solo los hace más lentos.
MAXIMO_CALCULO = 2

T = TypeVar("T")


class SinTurnoError(Exception):
    """El trabajo no llegó a empezar dentro de la espera pedida."""


class TrabajosEnHilos:
    def __init__(self, maximo: int) -> None:
        self._cupo = asyncio.Semaphore(maximo)
        self._turnos: dict[str, tuple[asyncio.Lock, int]] = {}

    async def ejecutar(
        self, trabajo: Callable[[], T], clave: str = "", espera_seg: float | None = None
    ) -> T:
        """Corre `trabajo` en un hilo. Primero espera su turno y recién después pide cupo: los
        mensajes en espera de una conversación no le quitan lugar a las otras.

        Con `espera_seg`, si no empezó en ese tiempo lanza `SinTurnoError`. Ya empezado, no se
        corta."""
        plazo = asyncio.timeout(espera_seg)
        try:
            async with plazo, self._turno(clave), self._cupo:
                plazo.reschedule(None)
                return await run_in_threadpool(trabajo)
        except TimeoutError:
            if plazo.expired():
                raise SinTurnoError from None
            raise  # lo lanzó el trabajo

    @asynccontextmanager
    async def _turno(self, clave: str) -> AsyncIterator[None]:
        if not clave:
            yield
            return
        cerrojo, en_uso = self._turnos.get(clave, (asyncio.Lock(), 0))
        self._turnos[clave] = (cerrojo, en_uso + 1)
        try:
            async with cerrojo:
                yield
        finally:
            restantes = self._turnos[clave][1] - 1
            if restantes:
                self._turnos[clave] = (cerrojo, restantes)
            else:
                del self._turnos[clave]
