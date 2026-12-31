# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/csp.py
"""Conteos de informes de la CSP, en un archivo propio: no compite con la base del sitio.

Solo día, directiva, destino y cantidad. El archivo está acotado: hay un tope de destinos
distintos por día (el resto cae en «otro») y los días de más de 90 se borran.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

DIAS = 90
MAX_DESTINOS_POR_DIA = 200
NOMBRE_ARCHIVO = "csp-informes.db"


class ConteosCspSQLite:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        conexion = sqlite3.connect(self._ruta, timeout=0.5)
        try:
            with conexion:
                conexion.execute(
                    "CREATE TABLE IF NOT EXISTS csp_conteos (dia TEXT, directiva TEXT, "
                    "destino TEXT, cantidad INTEGER, PRIMARY KEY (dia, directiva, destino))"
                )
                yield conexion
        finally:
            conexion.close()

    @staticmethod
    def _purgar(conexion: sqlite3.Connection, hoy: date) -> int:
        limite = (hoy - timedelta(days=DIAS)).isoformat()
        return conexion.execute("DELETE FROM csp_conteos WHERE dia < ?", (limite,)).rowcount

    def purgar(self, hoy: date) -> int:
        with self._conexion() as conexion:
            return self._purgar(conexion, hoy)

    def sumar(self, dia: date, violaciones: Sequence[tuple[str, str]]) -> None:
        texto = dia.isoformat()
        with self._conexion() as conexion:
            self._purgar(conexion, dia)
            conocidos = {
                fila[0]
                for fila in conexion.execute(
                    "SELECT DISTINCT destino FROM csp_conteos WHERE dia = ?", (texto,)
                )
            }
            for directiva, destino in violaciones:
                if destino not in conocidos:
                    if len(conocidos) >= MAX_DESTINOS_POR_DIA:
                        destino = "otro"
                    conocidos.add(destino)
                conexion.execute(
                    "INSERT INTO csp_conteos VALUES (?, ?, ?, 1) ON CONFLICT "
                    "(dia, directiva, destino) DO UPDATE SET cantidad = cantidad + 1",
                    (texto, directiva, destino),
                )

    def resumen(self) -> list[tuple[str, str, str, int]]:
        with self._conexion() as conexion:
            consulta = "SELECT * FROM csp_conteos ORDER BY dia DESC, cantidad DESC"
            return [(str(a), str(b), str(c), int(d)) for a, b, c, d in conexion.execute(consulta)]
