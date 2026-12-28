# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/mysql/repositories/migraciones.py
"""Migraciones versionadas del esquema (solo esquema, nunca datos).

Cada archivo `NNNN_nombre.sql` se aplica una sola vez, en orden, dentro de una transacción. La tabla
`schema_migraciones` guarda qué versiones ya están aplicadas. Un archivo ya aplicado no se modifica:
los cambios van en una migración nueva.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

_TABLA_CONTROL = (
    "CREATE TABLE IF NOT EXISTS schema_migraciones ("
    "version VARCHAR(50) NOT NULL PRIMARY KEY, aplicada_en DATETIME NOT NULL)"
)


def _sentencias(sql: str) -> list[str]:
    """Separa un archivo en sentencias. Los archivos no llevan ';' dentro de cadenas."""
    sin_comentarios = "\n".join(
        linea for linea in sql.splitlines() if not linea.lstrip().startswith("--")
    )
    return [s.strip() for s in sin_comentarios.split(";") if s.strip()]


def aplicar_migraciones(conexion: Any, carpeta: Path, marcador: str = "%s") -> list[str]:
    """Aplica las migraciones pendientes. Devuelve las versiones aplicadas en esta corrida."""
    cur = conexion.cursor()
    cur.execute(_TABLA_CONTROL)
    cur.execute("SELECT version FROM schema_migraciones")
    ya = {fila[0] for fila in cur.fetchall()}
    aplicadas: list[str] = []
    marca = "?" if marcador == "?" else "%s"
    for archivo in sorted(carpeta.glob("*.sql")):
        version = archivo.stem
        if version in ya:
            continue
        for sentencia in _sentencias(archivo.read_text(encoding="utf-8")):
            cur.execute(sentencia)
        cur.execute(
            f"INSERT INTO schema_migraciones (version, aplicada_en) VALUES ({marca}, {marca})",
            (version, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conexion.commit()
        aplicadas.append(version)
    return aplicadas
