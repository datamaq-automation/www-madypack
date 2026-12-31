# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/chatwoot.py
"""Estado de Chatwoot compartido entre procesos (T9a) sobre la misma SQLite del asistente.

Tablas nuevas y aditivas: `asistente_chatwoot_vinculos` (sesión ↔ conversación ↔ contacto),
`asistente_chatwoot_entrantes` (mensajes de operador pendientes para el widget, con dedupe por
`mensaje_id`), `asistente_bot_estados` (estado del Agent Bot por conversación),
`asistente_bot_mensajes` (ids de los mensajes que atiende o atendió el bot, sin contenido; la usa
`turnos_bot.py`), `asistente_bot_turnos` (quién está atendiendo cada conversación; también de
`turnos_bot.py`) y `asistente_contadores` (cuentas del Agent Bot, sumadas entre procesos). Revertir
es DROP TABLE de las seis.

Dos workers escriben la misma base: la base va en WAL (lectores y escritor no se bloquean) y cada
conexión espera hasta `_ESPERA_SEG` antes de fallar por bloqueo.

Retención (SPEC 14): cada fila tiene `actualizado_en`. El estado del bot y los ids de los
mensajes que atendió vencen a los 7 días; los vínculos y los mensajes pendientes, al plazo de datos
(12 meses). Una fila sin fecha se borra.
"""

from __future__ import annotations

import fcntl
import json
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.models.utiles import _modo_privado

_ESPERA_SEG: Final = 10
_ENTERO_MAXIMO: Final = 2**63 - 1  # el mayor que admite SQLite; el cursor llega del visitante
DIAS_ESTADO_BOT: Final = 7
TABLA_ESTADO: Final = "asistente_bot_estados"
TABLA_MENSAJES_BOT: Final = "asistente_bot_mensajes"
TABLA_TURNOS_BOT: Final = "asistente_bot_turnos"
TABLA_VINCULOS: Final = "asistente_chatwoot_vinculos"
TABLAS_DATOS: Final = (TABLA_VINCULOS, "asistente_chatwoot_entrantes")
# Las que van por conversación y vencen a los `DIAS_ESTADO_BOT`.
TABLAS_BOT: Final = (TABLA_ESTADO, TABLA_MENSAJES_BOT, TABLA_TURNOS_BOT)

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS asistente_chatwoot_vinculos (
    sesion_id      TEXT PRIMARY KEY,
    remota_id      TEXT NOT NULL UNIQUE,
    source_id      TEXT NOT NULL,
    actualizado_en TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS asistente_chatwoot_entrantes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    sesion_id      TEXT NOT NULL,
    mensaje_id     TEXT NOT NULL UNIQUE,
    contenido      TEXT NOT NULL,
    actualizado_en TEXT NOT NULL DEFAULT '',
    pasos          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS asistente_chatwoot_entrantes_sesion
    ON asistente_chatwoot_entrantes (sesion_id, id);
CREATE TABLE IF NOT EXISTS asistente_bot_estados (
    remota_id      TEXT PRIMARY KEY,
    datos          TEXT NOT NULL,
    actualizado_en TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS asistente_bot_mensajes (
    mensaje_id     TEXT PRIMARY KEY,
    remota_id      TEXT NOT NULL,
    dueno          TEXT NOT NULL,
    terminado      INTEGER NOT NULL DEFAULT 0,
    actualizado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS asistente_bot_mensajes_remota ON asistente_bot_mensajes (remota_id);
CREATE TABLE IF NOT EXISTS asistente_bot_turnos (
    remota_id      TEXT PRIMARY KEY,
    dueno          TEXT NOT NULL,
    actualizado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asistente_contadores (
    clave TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
);
"""


def _ahora() -> str:
    return datetime.now(UTC).isoformat()


def _conectar(ruta: Path) -> sqlite3.Connection:
    con = sqlite3.connect(ruta, timeout=_ESPERA_SEG)
    con.execute(f"PRAGMA busy_timeout = {_ESPERA_SEG * 1000}")
    return con


def _preparar(ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    _modo_privado(ruta)  # 0600 con datos personales, y también el -wal y el -shm
    # El cambio a WAL no espera busy_timeout: con otro proceso escribiendo falla al instante
    # («database is locked»). Por eso el arranque entero (modo, esquema y migración) va bajo un
    # flock: un solo proceso a la vez prepara la base. Los demás esperan y ven el modo ya cambiado.
    with open(ruta.with_name(ruta.name + ".arranque.lock"), "a") as candado:
        fcntl.flock(candado, fcntl.LOCK_EX)
        with closing(_conectar(ruta)) as con:
            if con.execute("PRAGMA journal_mode").fetchone()[0].lower() != "wal":
                con.execute("PRAGMA journal_mode = WAL")
            con.executescript(_ESQUEMA)
            _migrar(con)


def _migrar(con: sqlite3.Connection) -> None:
    """Agrega las columnas nuevas a las tablas creadas antes. Dos workers arrancan a la vez:
    la migración va en una transacción `BEGIN IMMEDIATE`, así que el segundo espera al primero y
    vuelve a mirar las columnas con el lock tomado (si no, intenta agregar la columna dos veces)."""
    con.isolation_level = None
    con.execute("BEGIN IMMEDIATE")
    try:
        nuevas = [(tabla, "actualizado_en") for tabla in (*TABLAS_DATOS, TABLA_ESTADO)]
        for tabla, columna in (*nuevas, ("asistente_chatwoot_entrantes", "pasos")):
            columnas = {fila[1] for fila in con.execute(f"PRAGMA table_info({tabla})")}
            if columna not in columnas:
                con.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} TEXT NOT NULL DEFAULT ''")
    except sqlite3.Error:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")  # la conexión es solo de arranque: se cierra después


class EstadoChatwootSQLite:
    """Vínculos y mensajes pendientes compartidos. Implementa `EstadoChatwootRepository`."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        _preparar(ruta)

    def vincular(self, sesion_id: str, remota_id: str, source_id: str) -> None:
        with closing(_conectar(self._ruta)) as con, con:
            con.execute(
                "INSERT INTO asistente_chatwoot_vinculos "
                "(sesion_id, remota_id, source_id, actualizado_en) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(sesion_id) DO UPDATE SET "
                "remota_id = excluded.remota_id, source_id = excluded.source_id, "
                "actualizado_en = excluded.actualizado_en",
                (sesion_id, remota_id, source_id, _ahora()),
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
                "(sesion_id, mensaje_id, contenido, actualizado_en, pasos) "
                "VALUES (?, ?, ?, ?, ?)",
                (sesion_id, mensaje.id, mensaje.contenido, _ahora(), mensaje.pasos),
            )
            return cursor.rowcount == 1

    def entrantes(self, sesion_id: str, desde: int) -> tuple[list[MensajeOperador], int]:
        """Los mensajes desde la posición `desde` y la posición que sigue."""
        inicio = max(0, min(desde, _ENTERO_MAXIMO))
        with closing(_conectar(self._ruta)) as con:
            filas = con.execute(
                "SELECT mensaje_id, contenido, pasos FROM asistente_chatwoot_entrantes "
                "WHERE sesion_id = ? ORDER BY id LIMIT -1 OFFSET ?",
                (sesion_id, inicio),
            ).fetchall()
            siguiente = inicio + len(filas)
            if not filas and inicio:  # el cursor puede haber quedado más allá del final
                total = con.execute(
                    "SELECT COUNT(*) FROM asistente_chatwoot_entrantes WHERE sesion_id = ?",
                    (sesion_id,),
                ).fetchone()[0]
                siguiente = min(inicio, int(total))
        nuevos = [
            MensajeOperador(str(mid), sesion_id, str(texto), str(pasos))
            for mid, texto, pasos in filas
        ]
        return nuevos, siguiente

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
                "INSERT INTO asistente_bot_estados (remota_id, datos, actualizado_en) "
                "VALUES (?, ?, ?) ON CONFLICT(remota_id) DO UPDATE SET datos = "
                "CASE WHEN json_extract(asistente_bot_estados.datos, '$.silenciada') "
                "THEN json_set(excluded.datos, '$.silenciada', json('true')) "
                "ELSE excluded.datos END, actualizado_en = excluded.actualizado_en",
                (remota_id, json.dumps(datos, ensure_ascii=False, sort_keys=True), _ahora()),
            )

    def silenciar(self, remota_id: str, inicial: dict[str, Any]) -> bool:
        with closing(_conectar(self._ruta)) as con, con:
            cursor = con.execute(
                "INSERT INTO asistente_bot_estados (remota_id, datos, actualizado_en) "
                "VALUES (?, ?, ?) ON CONFLICT(remota_id) DO UPDATE SET "
                "datos = json_set(asistente_bot_estados.datos, '$.silenciada', json('true')), "
                "actualizado_en = excluded.actualizado_en "
                "WHERE NOT coalesce(json_extract(asistente_bot_estados.datos, '$.silenciada'), 0)",
                (remota_id, json.dumps(inicial, ensure_ascii=False, sort_keys=True), _ahora()),
            )
            return cursor.rowcount == 1


class ContadoresSQLite:
    """Cuentas que suman todos los procesos del servicio. No guardan datos personales."""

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


def suprimir_conversaciones(
    con: sqlite3.Connection, claves: Iterable[str], *, simular: bool
) -> tuple[int, list[str]]:
    """Borra (o cuenta, si `simular`) lo guardado de esas conversaciones: asistente, vínculo,
    mensajes de operador, estado del bot e ids que atendió. Cada clave es un id de sesión o
    de Chatwoot.

    Devuelve cuántas filas y los ids de Chatwoot hallados: allá hay que borrar aparte. No abre ni
    confirma la transacción: la maneja quien llama. Una tabla que no existe no cuenta.
    """
    existentes = {fila[0] for fila in con.execute("SELECT name FROM sqlite_master")}
    buscadas = set(claves)
    vinculos = _vinculos_de(con, buscadas) if TABLA_VINCULOS in existentes else []
    sesiones = buscadas | {sesion_id for sesion_id, _ in vinculos}
    halladas = {remota_id for _, remota_id in vinculos}
    objetivos = (
        ("asistente_conversaciones", "id", sesiones),
        *((tabla, "sesion_id", sesiones) for tabla in TABLAS_DATOS),
        *((t, "remota_id", buscadas | halladas) for t in TABLAS_BOT),
    )
    total = sum(
        _suprimir_filas(con, tabla, columna, ids, simular)
        for tabla, columna, ids in objetivos
        if tabla in existentes
    )
    return total, sorted(halladas)


def _vinculos_de(con: sqlite3.Connection, claves: set[str]) -> list[tuple[str, str]]:
    filas = con.execute(f"SELECT sesion_id, remota_id FROM {TABLA_VINCULOS}").fetchall()
    return [(sesion, remota) for sesion, remota in filas if claves & {sesion, remota}]


def _suprimir_filas(
    con: sqlite3.Connection, tabla: str, columna: str, ids: set[str], simular: bool
) -> int:
    condicion = f"FROM {tabla} WHERE {columna} = ?"
    if simular:
        return sum(
            int(con.execute(f"SELECT COUNT(*) {condicion}", (id_,)).fetchone()[0]) for id_ in ids
        )
    return sum(con.execute(f"DELETE {condicion}", (id_,)).rowcount for id_ in ids)


def purgar_estado_chatwoot(
    ruta: Path, ahora: datetime, corte_datos: datetime, *, simular: bool
) -> int:
    """Borra (o cuenta, si `simular`) las filas vencidas del estado de Chatwoot. Devuelve cuántas.

    `corte_datos` es el límite del plazo de datos (12 meses, lo calcula quien llama).
    Una fila sin fecha (`actualizado_en` vacío) se considera vencida: no hay forma de saber su edad.
    Si la base no tiene estas tablas (el asistente nunca corrió con T9), no hay nada que purgar.
    """
    if not ruta.exists():
        return 0
    corte_estado = (ahora - timedelta(days=DIAS_ESTADO_BOT)).isoformat()
    vencidas = [
        *((t, corte_estado) for t in TABLAS_BOT),
        *((t, corte_datos.isoformat()) for t in TABLAS_DATOS),
    ]
    con = sqlite3.connect(ruta, timeout=_ESPERA_SEG)
    try:
        existentes = {fila[0] for fila in con.execute("SELECT name FROM sqlite_master")}
        total = 0
        for tabla, corte in vencidas:
            if tabla in existentes:
                total += _purgar_tabla(con, tabla, corte, simular)
        if not simular:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return total


def _purgar_tabla(con: sqlite3.Connection, tabla: str, corte: str, simular: bool) -> int:
    condicion = "actualizado_en < ? OR actualizado_en = ''"
    if simular:
        fila = con.execute(f"SELECT COUNT(*) FROM {tabla} WHERE {condicion}", (corte,)).fetchone()
        return int(fila[0])
    con.execute("PRAGMA secure_delete = ON")
    with con:
        cursor = con.execute(f"DELETE FROM {tabla} WHERE {condicion}", (corte,))
    return int(cursor.rowcount)
