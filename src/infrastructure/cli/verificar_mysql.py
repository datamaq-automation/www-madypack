# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/verificar_mysql.py
"""Verificación de la base MySQL desde el propio release (no necesita la carpeta tests/).

Uso (DevOps, como el usuario de la app, desde current/backend con el venv del release):

    PYTHONPATH=src <raiz>/venv/bin/python -m infrastructure.cli.verificar_mysql
    (credenciales: MADY_MYSQL_OPCIONES=/ruta/opciones.cnf, o las variables MADY_MYSQL_*)

Qué hace: aplica las migraciones pendientes (solo esquema), escribe una clave de prueba con prefijo
«test-integracion/», comprueba historial y vigencia, y la borra. No toca otras filas.
Imprime cuántas filas con ese prefijo quedan (debe dar 0 al terminar). Sin contraseñas en la salida.
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import src.adapters.costeo as adaptadores
from src.adapters.costeo.gateways.config_mysql import (
    ConfiguracionMysqlInvalida,
    desde_entorno,
)
from src.infrastructure.mysql.repositories.conexion import conectar
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones
from src.infrastructure.mysql.repositories.repositorio_valores_sql import (
    TABLA,
    RepositorioDeValoresSQL,
)
from src.infrastructure.settings.config import entorno_actual

PREFIJO = "test-integracion/"
CARPETA_MIGRACIONES = Path(adaptadores.__file__).parent / "migraciones_sql"


def contar_prueba(con: Any, marcador: str = "%s") -> int:
    cur = con.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {TABLA} WHERE clave LIKE {marcador}", (PREFIJO + "%",))
    return int(cur.fetchone()[0])


def verificar(con: Any, marcador: str = "%s") -> dict[str, object]:
    """Ejecuta la verificación sobre una conexión abierta. Devuelve el resultado (sin secretos)."""
    aplicar_migraciones(con, CARPETA_MIGRACIONES, marcador=marcador)
    repo = RepositorioDeValoresSQL(con, marcador=marcador)
    clave = PREFIJO + "verificacion"
    resultado: dict[str, object] = {"historial_ok": False, "vigencia_ok": False}
    try:
        repo.registrar(
            clave, "100", date(2026, 10, 1), "verificacion-release", datetime(2026, 11, 29)
        )
        repo.registrar(
            clave, "120", date(2026, 12, 1), "verificacion-release", datetime(2026, 11, 29)
        )
        historial = repo.historial(clave)
        resultado["historial_ok"] = len(historial) == 2
        valor = repo.vigente(clave, date(2026, 12, 5))
        resultado["vigencia_ok"] = valor is not None and valor.contenido == "120"
    finally:
        cur = con.cursor()
        cur.execute(f"DELETE FROM {TABLA} WHERE clave LIKE {marcador}", (PREFIJO + "%",))
        con.commit()
    resultado["filas_de_prueba_restantes"] = contar_prueba(con, marcador)
    return resultado


def main(argv: list[str] | None = None) -> int:
    try:
        cfg = desde_entorno(dict(entorno_actual()))
    except ConfiguracionMysqlInvalida as error:
        print(f"verificar_mysql: {error}", file=sys.stderr)
        return 2
    con = conectar(cfg)
    try:
        resultado = verificar(con, marcador="%s")
    except Exception as error:  # el error se muestra por tipo: no puede traer la clave
        print(f"verificar_mysql: falló ({type(error).__name__})", file=sys.stderr)
        return 1
    finally:
        con.close()
    print(f"verificar_mysql: {resultado}")
    ok = bool(resultado["historial_ok"]) and bool(resultado["vigencia_ok"])
    ok = ok and resultado["filas_de_prueba_restantes"] == 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
