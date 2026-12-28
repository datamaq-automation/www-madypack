# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/mysql/repositories/conexion.py
"""Conexión DB-API MySQL con PyMySQL aislada en infraestructura."""

from __future__ import annotations

from typing import Any

import pymysql
from src.adapters.costeo.gateways.config_mysql import ConfiguracionMysqlGateway


def conectar(cfg: ConfiguracionMysqlGateway) -> Any:
    """Abre una conexión MySQL con autocommit desactivado."""
    return pymysql.connect(
        host=cfg.host,
        port=cfg.puerto,
        user=cfg.usuario,
        password=cfg.clave,
        database=cfg.base,
        charset="utf8mb4",
        autocommit=False,
    )
