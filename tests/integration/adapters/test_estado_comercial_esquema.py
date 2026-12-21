# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_estado_comercial_esquema.py
"""Esquema del seguimiento comercial: migración aditiva, reversible y sin tocar datos."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.application.cotizaciones.dtos.cotizacion import ESTADOS_COMERCIALES
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro

NUEVAS = ("estado_comercial", "primera_respuesta_en")


def _columnas(ruta: Path) -> set[str]:
    con = sqlite3.connect(ruta)
    try:
        return {f[1] for f in con.execute("PRAGMA table_info(cotizaciones)")}
    finally:
        con.close()


def test_una_cotizacion_nueva_nace_nueva_y_sin_primera_respuesta(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    guardada, creada = repo.guardar_si_nueva(_registro())
    assert creada
    assert guardada.estado_comercial == "nueva"
    assert guardada.primera_respuesta_en is None


def test_la_migracion_agrega_las_columnas_y_deja_las_filas_existentes_en_nueva(
    tmp_path: Path,
) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(_registro("fp:1"))
    repo.guardar_si_nueva(_registro("fp:2"))
    # Se simula una base anterior a este cambio: sin las columnas nuevas.
    con = sqlite3.connect(ruta)
    for columna in NUEVAS:
        con.execute(f"ALTER TABLE cotizaciones DROP COLUMN {columna}")
    con.commit()
    antes = con.execute("SELECT id, clave, nombre, email, creada_en FROM cotizaciones").fetchall()
    con.close()
    assert not set(NUEVAS) & _columnas(ruta)

    reabierto = RepositorioSQLite(ruta)  # migra al abrir

    assert set(NUEVAS) <= _columnas(ruta)
    con = sqlite3.connect(ruta)
    despues = con.execute("SELECT id, clave, nombre, email, creada_en FROM cotizaciones").fetchall()
    estados = {f[0] for f in con.execute("SELECT estado_comercial FROM cotizaciones")}
    con.close()
    assert despues == antes  # los datos existentes quedan intactos
    assert estados == {"nueva"}
    assert reabierto.obtener_por_clave("fp:1") is not None


def test_abrir_dos_veces_es_idempotente(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta).guardar_si_nueva(_registro())
    RepositorioSQLite(ruta)
    RepositorioSQLite(ruta)
    assert set(NUEVAS) <= _columnas(ruta)


def test_la_migracion_es_reversible_sin_perder_filas(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta).guardar_si_nueva(_registro())
    con = sqlite3.connect(ruta)
    for columna in NUEVAS:
        con.execute(f"ALTER TABLE cotizaciones DROP COLUMN {columna}")
    con.commit()
    assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 1
    con.close()


def test_los_estados_son_cinco_y_empiezan_en_nueva() -> None:
    assert ESTADOS_COMERCIALES[0] == "nueva"
    assert len(set(ESTADOS_COMERCIALES)) == 5
