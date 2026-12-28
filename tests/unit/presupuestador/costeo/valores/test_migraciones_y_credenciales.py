# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_migraciones_y_credenciales.py
"""Migraciones sin datos, idempotentes, y credenciales solo desde el entorno. Valores ficticios."""

import sqlite3
from pathlib import Path

import pytest
from src.adapters.costeo.gateways.config_mysql import (
    ConfiguracionMysqlInvalida,
    desde_entorno,
)
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones

from tests.unit.presupuestador.costeo.valores.conftest import CARPETA_MIGRACIONES


def test_las_migraciones_solo_tienen_esquema_no_datos() -> None:
    for archivo in CARPETA_MIGRACIONES.glob("*.sql"):
        texto = archivo.read_text(encoding="utf-8").upper()
        assert "INSERT" not in texto and "UPDATE" not in texto and "DELETE" not in texto, (
            archivo.name
        )


def test_aplicar_dos_veces_no_repite_nada(tmp_path: Path) -> None:
    con = sqlite3.connect(tmp_path / "x.db")
    primera = aplicar_migraciones(con, CARPETA_MIGRACIONES, marcador="?")
    segunda = aplicar_migraciones(con, CARPETA_MIGRACIONES, marcador="?")
    assert primera == ["0001_valores_costeo", "0002_produccion"] and segunda == []
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"valores_costeo", "schema_migraciones"} <= tablas


def test_el_entorno_da_la_configuracion_y_la_clave_no_se_muestra() -> None:
    entorno = {
        "MADY_MYSQL_HOST": "db-ejemplo.test",
        "MADY_MYSQL_USUARIO": "usuario-ficticio",
        "MADY_MYSQL_CLAVE": "clave-ficticia-no-real",
        "MADY_MYSQL_BASE": "base_ficticia",
    }
    cfg = desde_entorno(entorno)
    assert cfg.puerto == 3306
    assert "clave-ficticia" not in repr(cfg) and "***" in repr(cfg)


def test_falta_una_variable_se_nombra_sin_mostrar_valores() -> None:
    with pytest.raises(ConfiguracionMysqlInvalida) as error:
        desde_entorno({"MADY_MYSQL_HOST": "h", "MADY_MYSQL_USUARIO": "u"})
    mensaje = str(error.value)
    assert "MADY_MYSQL_CLAVE" in mensaje and "MADY_MYSQL_BASE" in mensaje


def test_el_puerto_debe_ser_numero() -> None:
    entorno = {
        "MADY_MYSQL_HOST": "h",
        "MADY_MYSQL_USUARIO": "u",
        "MADY_MYSQL_CLAVE": "c",
        "MADY_MYSQL_BASE": "b",
        "MADY_MYSQL_PUERTO": "abc",
    }
    with pytest.raises(ConfiguracionMysqlInvalida):
        desde_entorno(entorno)
