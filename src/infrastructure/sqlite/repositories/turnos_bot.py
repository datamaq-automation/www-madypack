# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/turnos_bot.py
"""Mensajes que el Agent Bot atiende o ya atendió, en la base que comparten los procesos.

Usa las tablas `asistente_bot_mensajes` y `asistente_bot_turnos` de `chatwoot.py`: guardan ids,
nunca el contenido.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from src.domain.asistente.value_objects import TomaDeTurno
from src.infrastructure.sqlite.repositories.chatwoot import _conectar, _preparar

# Un turno hace hasta tres llamadas a Chatwoot de 5 s cada una. Pasado este plazo se da por cortado.
VENCE_SEG: Final = 60
_PAUSA_SEG: Final = 0.1


class TurnosBotSQLite:
    """Implementa `TurnosBotRepository`."""

    def __init__(
        self,
        ruta: Path,
        *,
        ahora: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._ruta = ruta
        self._ahora = ahora
        _preparar(ruta)

    def tomar(self, remota_id: str, mensaje_id: str, dueno: str) -> TomaDeTurno:
        ahora = self._ahora()
        vencido = (ahora - timedelta(seconds=VENCE_SEG)).isoformat()
        with closing(_conectar(self._ruta)) as con, con:
            cursor = con.execute(
                "INSERT INTO asistente_bot_mensajes "
                "(mensaje_id, remota_id, dueno, actualizado_en) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(mensaje_id) DO UPDATE SET "
                "dueno = excluded.dueno, actualizado_en = excluded.actualizado_en "
                "WHERE terminado = 0 AND asistente_bot_mensajes.actualizado_en < ?",
                (mensaje_id, remota_id, dueno, ahora.isoformat(), vencido),
            )
            if cursor.rowcount == 1:
                return TomaDeTurno.TOMADO
            fila = con.execute(
                "SELECT terminado FROM asistente_bot_mensajes WHERE mensaje_id = ?", (mensaje_id,)
            ).fetchone()
        return TomaDeTurno.ATENDIDO if fila[0] else TomaDeTurno.OCUPADO

    def terminar(self, mensaje_id: str, dueno: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "UPDATE asistente_bot_mensajes SET terminado = 1 "
                "WHERE mensaje_id = ? AND dueno = ?",
                (mensaje_id, dueno),
            )

    def soltar(self, mensaje_id: str, dueno: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "DELETE FROM asistente_bot_mensajes "
                "WHERE mensaje_id = ? AND dueno = ? AND terminado = 0",
                (mensaje_id, dueno),
            )

    def reabrir(self, mensaje_id: str, dueno: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "DELETE FROM asistente_bot_mensajes WHERE mensaje_id = ? AND dueno = ?",
                (mensaje_id, dueno),
            )

    def hay_posterior(self, remota_id: str, mensaje_id: str) -> bool:
        if not mensaje_id.isdigit():
            return False
        with closing(_conectar(self._ruta)) as con:
            fila = con.execute(
                "SELECT 1 FROM asistente_bot_mensajes WHERE remota_id = ? AND terminado = 1 "
                "AND CAST(mensaje_id AS INTEGER) > ? LIMIT 1",
                (remota_id, int(mensaje_id)),
            ).fetchone()
        return fila is not None

    def tomar_conversacion(self, remota_id: str, dueno: str, espera_seg: float = 0) -> bool:
        limite = time.monotonic() + espera_seg
        while not self._intentar_conversacion(remota_id, dueno):
            if time.monotonic() >= limite:
                return False
            time.sleep(_PAUSA_SEG)
        return True

    def _intentar_conversacion(self, remota_id: str, dueno: str) -> bool:
        ahora = self._ahora()
        vencido = (ahora - timedelta(seconds=VENCE_SEG)).isoformat()
        with closing(_conectar(self._ruta)) as con, con:
            cursor = con.execute(
                "INSERT INTO asistente_bot_turnos (remota_id, dueno, actualizado_en) "
                "VALUES (?, ?, ?) ON CONFLICT(remota_id) DO UPDATE SET "
                "dueno = excluded.dueno, actualizado_en = excluded.actualizado_en "
                "WHERE asistente_bot_turnos.actualizado_en < ?",
                (remota_id, dueno, ahora.isoformat(), vencido),
            )
            return cursor.rowcount == 1

    def soltar_conversacion(self, remota_id: str, dueno: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "DELETE FROM asistente_bot_turnos WHERE remota_id = ? AND dueno = ?",
                (remota_id, dueno),
            )
