# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/config_mysql.py
"""Credenciales de MySQL. Nunca en el repo ni en un archivo versionado.

Dos fuentes, sin duplicar secretos:
- Archivo de opciones: MADY_MYSQL_OPCIONES apunta a un archivo con sección [client] (user, password,
  host, database, port). Debe ser 0600 (sin permisos de grupo ni de otros). Si está, manda.
- Variables: MADY_MYSQL_HOST, MADY_MYSQL_PUERTO (3306 por defecto), MADY_MYSQL_USUARIO,
  MADY_MYSQL_CLAVE, MADY_MYSQL_BASE.
Los errores nombran qué falta o qué está mal, sin mostrar valores.
"""

from __future__ import annotations

import configparser
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ConfiguracionMysqlInvalida(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ConfiguracionMysqlGateway:
    host: str
    puerto: int
    usuario: str
    clave: str
    base: str

    def __repr__(self) -> str:  # la clave nunca aparece en logs ni en mensajes
        return (
            f"ConfiguracionMysqlGateway(host={self.host!r}, puerto={self.puerto}, "
            f"base={self.base!r}, clave=***)"
        )


def _desde_opciones(ruta: Path) -> ConfiguracionMysqlGateway:
    try:
        modo = stat.S_IMODE(ruta.stat().st_mode)
    except FileNotFoundError:
        raise ConfiguracionMysqlInvalida("no existe el archivo de opciones de MySQL") from None
    if modo & 0o077:
        raise ConfiguracionMysqlInvalida(
            "el archivo de opciones de MySQL tiene permisos abiertos (use 0600)"
        )
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(ruta, encoding="utf-8")
    except configparser.Error:
        raise ConfiguracionMysqlInvalida(
            "el archivo de opciones de MySQL no se puede leer"
        ) from None
    if not parser.has_section("client"):
        raise ConfiguracionMysqlInvalida("el archivo de opciones no tiene la sección [client]")
    seccion = parser["client"]
    faltan = [k for k in ("user", "password", "host", "database") if not seccion.get(k, "").strip()]
    if faltan:
        raise ConfiguracionMysqlInvalida(f"faltan claves en [client]: {', '.join(faltan)}")
    try:
        puerto = int(seccion.get("port", "3306") or "3306")
    except ValueError:
        raise ConfiguracionMysqlInvalida("port en [client] debe ser un número") from None
    return ConfiguracionMysqlGateway(
        host=seccion["host"].strip(),
        puerto=puerto,
        usuario=seccion["user"].strip(),
        clave=seccion["password"],
        base=seccion["database"].strip(),
    )


def _desde_variables(entorno: Mapping[str, str]) -> ConfiguracionMysqlGateway:
    obligatorias = ("MADY_MYSQL_HOST", "MADY_MYSQL_USUARIO", "MADY_MYSQL_CLAVE", "MADY_MYSQL_BASE")
    faltan = [v for v in obligatorias if not entorno.get(v, "").strip()]
    if faltan:
        raise ConfiguracionMysqlInvalida(f"faltan variables: {', '.join(faltan)}")
    try:
        puerto = int(entorno.get("MADY_MYSQL_PUERTO", "3306") or "3306")
    except ValueError:
        raise ConfiguracionMysqlInvalida("MADY_MYSQL_PUERTO debe ser un número") from None
    return ConfiguracionMysqlGateway(
        host=entorno["MADY_MYSQL_HOST"].strip(),
        puerto=puerto,
        usuario=entorno["MADY_MYSQL_USUARIO"].strip(),
        clave=entorno["MADY_MYSQL_CLAVE"],
        base=entorno["MADY_MYSQL_BASE"].strip(),
    )


def desde_entorno(entorno: Mapping[str, str]) -> ConfiguracionMysqlGateway:
    """Si MADY_MYSQL_OPCIONES está definida, manda el archivo; si no, las variables."""
    ruta = entorno.get("MADY_MYSQL_OPCIONES", "").strip()
    if ruta:
        return _desde_opciones(Path(ruta))
    return _desde_variables(entorno)


def conectar(cfg: ConfiguracionMysqlGateway) -> Any:
    """Conexión DB-API con PyMySQL, importado aquí: el resto del código no depende del driver."""
    import pymysql  # import perezoso: solo el adaptador MySQL necesita el driver

    return pymysql.connect(
        host=cfg.host,
        port=cfg.puerto,
        user=cfg.usuario,
        password=cfg.clave,
        database=cfg.base,
        charset="utf8mb4",
        autocommit=False,
    )
