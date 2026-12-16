# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estado de Chatwoot compartido entre procesos (T9a) sobre la misma SQLite del asistente.

Tablas nuevas y aditivas: `asistente_chatwoot_vinculos` (sesión ↔ conversación ↔ contacto),
`asistente_chatwoot_entrantes` (mensajes de operador pendientes para el widget, con dedupe por
`mensaje_id`), `asistente_bot_estados` (estado del Agent Bot por conversación) y
`asistente_contadores` (cuentas del Agent Bot, sumadas entre procesos). Revertir es DROP TABLE de
las cuatro. No guardan texto del visitante más allá del mensaje pendiente que el widget ya muestra.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Final

from application.asistente.gateways.chatwoot import MensajeOperador

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS asistente_chatwoot_vinculos (
    sesion_id  TEXT PRIMARY KEY,
    remota_id  TEXT NOT NULL UNIQUE,
    source_id  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asistente_chatwoot_entrantes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    sesion_id  TEXT NOT NULL,
    mensaje_id TEXT NOT NULL UNIQUE,
    contenido  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS asistente_chatwoot_entrantes_sesion
    ON asistente_chatwoot_entrantes (sesion_id, id);
CREATE TABLE IF NOT EXISTS asistente_bot_estados (
    remota_id TEXT PRIMARY KEY,
    datos     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asistente_contadores (
    clave TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
);
"""


def _conectar(ruta: Path) -> sqlite3.Connection:
    return sqlite3.connect(ruta, timeout=5)


def _preparar(ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with closing(_conectar(ruta)) as con, con:
        con.executescript(_ESQUEMA)


class EstadoChatwootSQLite:
    """Vínculos y mensajes pendientes compartidos. Implementa `EstadoChatwoot`."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        _preparar(ruta)

    def vincular(self, sesion_id: str, remota_id: str, source_id: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "INSERT INTO asistente_chatwoot_vinculos (sesion_id, remota_id, source_id) "
                "VALUES (?, ?, ?) ON CONFLICT(sesion_id) DO UPDATE SET "
                "remota_id = excluded.remota_id, source_id = excluded.source_id",
                (sesion_id, remota_id, source_id),
            )

    def remota_de(self, sesion_id: str) -> str | None:
        return self._unico(
            "SELECT remota_id FROM asistente_chatwoot_vinculos WHERE sesion_id = ?", sesion_id
        )

    def source_de(self, sesion_id: str) -> str | None:
        return self._unico(
            "SELECT source_id FROM asistente_chatwoot_vinculos WHERE sesion_id = ?", sesion_id
        )

    def sesion_de(self, remota_id: str) -> str | None:
        return self._unico(
            "SELECT sesion_id FROM asistente_chatwoot_vinculos WHERE remota_id = ?", remota_id
        )

    def encolar(self, sesion_id: str, mensaje: MensajeOperador) -> bool:
        with closing(_conectar(self._ruta)) as con, con:
            cursor = con.execute(
                "INSERT OR IGNORE INTO asistente_chatwoot_entrantes "
                "(sesion_id, mensaje_id, contenido) VALUES (?, ?, ?)",
                (sesion_id, mensaje.id, mensaje.contenido),
            )
            return cursor.rowcount == 1

    def entrantes(self, sesion_id: str, desde: int) -> tuple[list[MensajeOperador], int]:
        with closing(_conectar(self._ruta)) as con:
            filas = con.execute(
                "SELECT mensaje_id, contenido FROM asistente_chatwoot_entrantes "
                "WHERE sesion_id = ? ORDER BY id",
                (sesion_id,),
            ).fetchall()
        inicio = max(0, min(desde, len(filas)))
        nuevos = [
            MensajeOperador(id=str(mid), conversacion_id=sesion_id, contenido=str(texto))
            for mid, texto in filas[inicio:]
        ]
        return nuevos, len(filas)

    def _unico(self, sql: str, clave: str) -> str | None:
        with closing(_conectar(self._ruta)) as con:
            fila = con.execute(sql, (clave,)).fetchone()
        return None if fila is None else str(fila[0])


class AlmacenEstadosBotSQLite:
    """Estado del Agent Bot por conversación, como JSON. Lo mapea el controlador."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        _preparar(ruta)

    def leer(self, remota_id: str) -> dict[str, Any] | None:
        with closing(_conectar(self._ruta)) as con:
            fila = con.execute(
                "SELECT datos FROM asistente_bot_estados WHERE remota_id = ?", (remota_id,)
            ).fetchone()
        return None if fila is None else dict(json.loads(fila[0]))

    def guardar(self, remota_id: str, datos: dict[str, Any]) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "INSERT INTO asistente_bot_estados (remota_id, datos) VALUES (?, ?) "
                "ON CONFLICT(remota_id) DO UPDATE SET datos = excluded.datos",
                (remota_id, json.dumps(datos, ensure_ascii=False, sort_keys=True)),
            )


class ContadoresSQLite:
    """Cuentas que suman todos los procesos del servicio."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        _preparar(ruta)

    def sumar(self, clave: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "INSERT INTO asistente_contadores (clave, valor) VALUES (?, 1) "
                "ON CONFLICT(clave) DO UPDATE SET valor = valor + 1",
                (clave,),
            )

    def leer(self) -> dict[str, int]:
        with closing(_conectar(self._ruta)) as con:
            filas = con.execute("SELECT clave, valor FROM asistente_contadores").fetchall()
        return {str(clave): int(valor) for clave, valor in filas}
