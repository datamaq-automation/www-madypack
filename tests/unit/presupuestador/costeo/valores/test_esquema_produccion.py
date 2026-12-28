# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_esquema_produccion.py
"""Esquema de producción (0002) sobre SQLite: tablas y clave de produccion_mensual."""

import sqlite3
from pathlib import Path

import pytest
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones

CARPETA = Path(__file__).resolve().parents[5] / "src" / "adapters" / "costeo" / "migraciones_sql"


def _conexion() -> sqlite3.Connection:
    conexion = sqlite3.connect(":memory:")
    aplicar_migraciones(conexion, CARPETA, marcador="?")
    conexion.commit()
    return conexion


def test_las_tres_tablas_existen_despues_de_migrar() -> None:
    con = _conexion()
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"produccion_mensual", "tirada", "importacion"} <= tablas


def test_produccion_mensual_no_duplica_periodo_y_fuente() -> None:
    con = _conexion()
    con.execute("INSERT INTO produccion_mensual VALUES ('2026-01', 'libro-ejemplo', 1000, 'v1')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO produccion_mensual VALUES ('2026-01', 'libro-ejemplo', 900, 'v2')")
