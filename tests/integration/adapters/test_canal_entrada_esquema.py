# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_canal_entrada_esquema.py
"""Canal de entrada (SPEC 20): migración aditiva, reversible y sin tocar datos."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import cast, get_args

import pytest
from src.application.cotizaciones.dtos.cotizacion import CANALES_ENTRADA
from src.domain.cotizaciones.entities import CanalEntrada
from src.domain.cotizaciones.value_objects import CANALES_ENTRADA as CANALES_DEL_EXPORT
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro


def _columnas(ruta: Path) -> set[str]:
    con = sqlite3.connect(ruta)
    try:
        return {f[1] for f in con.execute("PRAGMA table_info(cotizaciones)")}
    finally:
        con.close()


def test_sin_indicar_el_canal_la_cotizacion_es_del_formulario(tmp_path: Path) -> None:
    guardada, _ = RepositorioSQLite(tmp_path / "madypack.db").guardar_si_nueva(_registro())
    assert guardada.canal_entrada == "formulario"


@pytest.mark.parametrize("canal", CANALES_ENTRADA)
def test_guarda_y_lee_cada_canal(tmp_path: Path, canal: str) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    repo.guardar_si_nueva(replace(_registro("fp:c"), canal_entrada=cast(CanalEntrada, canal)))
    leida = repo.obtener_por_clave("fp:c")
    assert leida is not None
    assert leida.canal_entrada == canal


def test_la_migracion_deja_las_filas_existentes_como_formulario(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(_registro("fp:1"))
    con = sqlite3.connect(ruta)
    con.execute("ALTER TABLE cotizaciones DROP COLUMN canal_entrada")
    con.commit()
    antes = con.execute("SELECT id, clave, nombre, email, creada_en FROM cotizaciones").fetchall()
    con.close()
    assert "canal_entrada" not in _columnas(ruta)

    reabierto = RepositorioSQLite(ruta)  # migra al abrir

    con = sqlite3.connect(ruta)
    despues = con.execute("SELECT id, clave, nombre, email, creada_en FROM cotizaciones").fetchall()
    con.close()
    assert despues == antes
    leida = reabierto.obtener_por_clave("fp:1")
    assert leida is not None
    assert leida.canal_entrada == "formulario"


def test_un_canal_desconocido_se_lee_como_otro_y_la_base_no_se_toca(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(_registro("fp:x"))
    con = sqlite3.connect(ruta)
    con.execute("UPDATE cotizaciones SET canal_entrada = 'fax'")
    con.commit()
    leida = repo.obtener_por_clave("fp:x")
    assert leida is not None
    assert leida.canal_entrada == "otro"
    assert "canal_entrada desconocido en la base: 'fax'" in caplog.text
    assert con.execute("SELECT canal_entrada FROM cotizaciones").fetchall() == [("fax",)]
    con.close()


def test_los_canales_son_los_mismos_en_el_dominio_y_en_la_aplicacion() -> None:
    assert CANALES_ENTRADA == ("formulario", "correo", "asistente", "anuncio", "otro")
    assert CANALES_ENTRADA == CANALES_DEL_EXPORT == get_args(CanalEntrada)
