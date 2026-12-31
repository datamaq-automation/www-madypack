# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/medicion_turno.py
"""Cuánto tarda cada turno del Agent Bot y en qué se va el tiempo (#538).

Solo duraciones y el motivo de la decisión, que sale de una lista fija: ni texto, ni datos del
visitante, ni número de conversación. Un error al medir se registra y no llega al turno.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from contextvars import ContextVar, Token
from typing import Final, Literal

log = logging.getLogger("asistente.agent_bot")

# Chatwoot 4.20.1 corta el pedido a los 5 s si no se configura otra cosa.
LENTO_SEG: Final = 5.0
Parte = Literal["espera", "chatwoot", "precios"]


class Medicion:
    def __init__(self) -> None:
        self.inicio = time.perf_counter()
        self.segundos: dict[Parte, float] = {}
        self.llamadas: dict[Parte, int] = {}

    def sumar(self, parte: Parte, desde: float) -> None:
        self.segundos[parte] = self.segundos.get(parte, 0.0) + time.perf_counter() - desde
        self.llamadas[parte] = self.llamadas.get(parte, 0) + 1

    def _ms(self, parte: Parte) -> int:
        return round(self.segundos.get(parte, 0.0) * 1000)

    def registrar(self, motivo: str, bien: bool) -> None:
        total = time.perf_counter() - self.inicio
        log.info(
            "agent bot: turno bien=%s motivo=%s lento=%s total_ms=%d espera_ms=%d chatwoot_ms=%d "
            "chatwoot_llamadas=%d precios_ms=%d precios_llamadas=%d",
            "si" if bien else "no",
            motivo,
            "si" if total > LENTO_SEG else "no",
            round(total * 1000),
            self._ms("espera"),
            self._ms("chatwoot"),
            self.llamadas.get("chatwoot", 0),
            self._ms("precios"),
            self.llamadas.get("precios", 0),
        )


# El hilo que atiende el turno recibe una copia del contexto, con esta misma medición adentro.
_ACTUAL: ContextVar[Medicion | None] = ContextVar("medicion_turno", default=None)


def empezar() -> Token[Medicion | None]:
    return _ACTUAL.set(Medicion())


def terminar(anterior: Token[Medicion | None], motivo: str, bien: bool) -> None:
    medicion = _ACTUAL.get()
    _ACTUAL.reset(anterior)
    if medicion is None:
        return
    try:
        medicion.registrar(motivo, bien)
    except Exception:
        log.exception("agent bot: no se pudo registrar la duración del turno")


def sumar(parte: Parte, desde: float) -> None:
    """Suma a la medición en curso lo que pasó desde `desde` (`time.perf_counter`)."""
    medicion = _ACTUAL.get()
    if medicion is None:
        return
    try:
        medicion.sumar(parte, desde)
    except Exception:
        log.exception("agent bot: no se pudo medir una parte del turno")


def medir[T](parte: Parte, trabajo: Callable[[], T]) -> T:
    """Corre `trabajo` y suma lo que tardó, también si falla. Sin medición en curso, solo corre."""
    desde = time.perf_counter()
    try:
        return trabajo()
    finally:
        sumar(parte, desde)
