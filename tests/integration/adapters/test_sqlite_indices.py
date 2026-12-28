# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_sqlite_indices.py
"""Verifica PRAGMAs de rendimiento e índices creados por RepositorioSQLite (#205)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.infrastructure.sqlite.models import esquema
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite


def test_pragmas_rendimiento_e_indices(tmp_path: Path) -> None:
    ruta = tmp_path / "datos.db"
    repo = RepositorioSQLite(ruta)

    with repo._conectar() as con:
        sync = con.execute("PRAGMA synchronous").fetchone()[0]
        temp = con.execute("PRAGMA temp_store").fetchone()[0]
        indices = {
            fila["name"]
            for fila in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'cotizaciones'"
            ).fetchall()
        }

    assert sync == 1  # NORMAL
    assert temp == 2  # MEMORY
    assert {
        "cotizaciones_email_creada",
        "cotizaciones_estado_mail",
        "cotizaciones_estado_confirmacion",
    } <= indices


def test_migracion_indices_es_idempotente(tmp_path: Path) -> None:
    ruta = tmp_path / "existente.db"
    RepositorioSQLite(ruta)
    with sqlite3.connect(ruta) as con:
        esquema.migrar(con, 24)
        esquema.migrar(con, 24)
