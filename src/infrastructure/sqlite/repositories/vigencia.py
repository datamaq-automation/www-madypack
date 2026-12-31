# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/vigencia.py
"""Última actividad de una conversación del chat. Solo lee y actualiza fechas; no borra."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

_CONSULTAS = (
    "SELECT actualizada_en FROM asistente_conversaciones WHERE id = ?",
    "SELECT actualizado_en FROM asistente_chatwoot_vinculos WHERE sesion_id = ?",
    "SELECT MAX(actualizado_en) FROM asistente_chatwoot_entrantes WHERE sesion_id = ?",
)


class ActividadSQLite:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def ultima(self, id_: str) -> datetime | None:
        """None si la conversación no tiene ninguna fecha (o no existe)."""
        fechas: list[datetime] = []
        with closing(sqlite3.connect(self._ruta, timeout=2)) as con:
            for consulta in _CONSULTAS:
                try:
                    fila = con.execute(consulta, (id_,)).fetchone()
                except sqlite3.OperationalError as exc:
                    if "no such table" not in str(exc):
                        raise
                    continue
                if fila and fila[0]:
                    fecha = datetime.fromisoformat(fila[0])
                    fechas.append(fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC))
        return max(fechas, default=None)

    def tocar(self, id_: str, ahora: datetime) -> None:
        """Un mensaje del visitante cuenta como actividad aunque nadie conteste."""
        with closing(sqlite3.connect(self._ruta, timeout=2)) as con, con:
            con.execute(
                "UPDATE asistente_chatwoot_vinculos SET actualizado_en = ? WHERE sesion_id = ?",
                (ahora.astimezone(UTC).isoformat(), id_),
            )
