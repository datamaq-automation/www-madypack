# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_opciones_y_verificacion.py
"""Archivo de opciones de MySQL (0600, [client]) y verificación en el release. Valores ficticios."""

import sqlite3
from pathlib import Path

import pytest
from src.adapters.costeo.gateways.config_mysql import (
    ConfiguracionMysqlInvalida,
    desde_entorno,
)
from src.infrastructure.cli.verificar_mysql import CARPETA_MIGRACIONES, verificar


def _opciones(tmp_path: Path, contenido: str, modo: int = 0o600) -> Path:
    ruta = tmp_path / "opciones.cnf"
    ruta.write_text(contenido, encoding="utf-8")
    ruta.chmod(modo)
    return ruta


CONTENIDO = (
    "[client]\nuser = usuario-ficticio\npassword = clave-ficticia-no-real\n"
    "host = db-ejemplo.test\ndatabase = base_ficticia\nport = 3307\n"
)


def test_el_archivo_de_opciones_da_la_configuracion(tmp_path: Path) -> None:
    cfg = desde_entorno({"MADY_MYSQL_OPCIONES": str(_opciones(tmp_path, CONTENIDO))})
    assert (cfg.host, cfg.puerto, cfg.usuario, cfg.base) == (
        "db-ejemplo.test",
        3307,
        "usuario-ficticio",
        "base_ficticia",
    )
    assert "clave-ficticia" not in repr(cfg)


def test_el_archivo_con_permisos_abiertos_se_rechaza(tmp_path: Path) -> None:
    ruta = _opciones(tmp_path, CONTENIDO, modo=0o644)
    with pytest.raises(ConfiguracionMysqlInvalida, match="permisos"):
        desde_entorno({"MADY_MYSQL_OPCIONES": str(ruta)})


def test_sin_seccion_client_o_sin_clave_se_nombra_lo_que_falta(tmp_path: Path) -> None:
    with pytest.raises(ConfiguracionMysqlInvalida, match=r"\[client\]"):
        desde_entorno({"MADY_MYSQL_OPCIONES": str(_opciones(tmp_path, "[otra]\nx=1\n"))})
    sin_clave = "[client]\nuser = u\nhost = h\ndatabase = b\n"
    with pytest.raises(ConfiguracionMysqlInvalida, match="password"):
        desde_entorno({"MADY_MYSQL_OPCIONES": str(_opciones(tmp_path, sin_clave))})


def test_el_archivo_manda_sobre_las_variables(tmp_path: Path) -> None:
    entorno = {
        "MADY_MYSQL_OPCIONES": str(_opciones(tmp_path, CONTENIDO)),
        "MADY_MYSQL_HOST": "otro.test",
        "MADY_MYSQL_USUARIO": "x",
        "MADY_MYSQL_CLAVE": "y",
        "MADY_MYSQL_BASE": "z",
    }
    assert desde_entorno(entorno).host == "db-ejemplo.test"


def test_la_verificacion_pasa_y_no_deja_filas_de_prueba(tmp_path: Path) -> None:
    con = sqlite3.connect(tmp_path / "v.db")
    resultado = verificar(con, marcador="?")
    assert resultado == {
        "historial_ok": True,
        "vigencia_ok": True,
        "filas_de_prueba_restantes": 0,
    }
    assert "valores_costeo" in {f[0] for f in con.execute("SELECT name FROM sqlite_master")}
    assert CARPETA_MIGRACIONES.is_dir()
