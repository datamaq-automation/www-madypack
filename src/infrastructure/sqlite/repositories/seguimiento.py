# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/seguimiento.py
"""Marca de consulta respondida sobre las columnas de seguimiento comercial."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


class SeguimientoSQLite:
    """Implementa `SeguimientoRepository`."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def existe(self, id_: int) -> bool:
        with closing(sqlite3.connect(self._ruta, timeout=5)) as con:
            fila = con.execute("SELECT 1 FROM cotizaciones WHERE id = ?", (id_,)).fetchone()
        return fila is not None

    def marcar_contestada(self, id_: int, momento: datetime) -> bool:
        """Solo desde «nueva», en una sola operación: repetirlo no cambia la fecha."""
        with closing(sqlite3.connect(self._ruta, timeout=5)) as con, con:
            cursor = con.execute(
                "UPDATE cotizaciones SET estado_comercial = 'contactada', "
                "primera_respuesta_en = COALESCE(primera_respuesta_en, ?) "
                "WHERE id = ? AND estado_comercial = 'nueva'",
                (momento.isoformat(), id_),
            )
            return cursor.rowcount == 1
