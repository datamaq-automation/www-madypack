"""Repositorio de cotizaciones sobre SQLite. La base vive fuera de frontend/ (carpeta pública)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, cast

from cotizaciones.application.modelos import EstadoConfirmacion, EstadoMail, Registro
from cotizaciones.domain.cotizacion import Cotizacion

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS cotizaciones (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    clave                  TEXT    NOT NULL UNIQUE,
    creada_en              TEXT    NOT NULL,
    nombre                 TEXT    NOT NULL,
    empresa                TEXT    NOT NULL,
    email                  TEXT    NOT NULL,
    celular                TEXT    NOT NULL,
    cantidad               INTEGER NOT NULL,
    tamano                 TEXT    NOT NULL,
    manija                 TEXT    NOT NULL,
    papel                  TEXT    NOT NULL,
    logo                   TEXT    NOT NULL,
    comentarios            TEXT    NOT NULL,
    acepta_promociones     INTEGER NOT NULL CHECK (acepta_promociones IN (0, 1)),
    consentimiento_at      TEXT    NOT NULL,
    consentimiento_version TEXT    NOT NULL,
    estado_mail            TEXT    NOT NULL CHECK (estado_mail IN ('pendiente', 'enviado')),
    estado_confirmacion    TEXT    NOT NULL CHECK (
        estado_confirmacion IN ('pendiente', 'enviada', 'fallida', 'no_aplica')),
    ip_hash                TEXT    NOT NULL,
    retencion_hasta        TEXT
);
CREATE TABLE IF NOT EXISTS intentos (
    ip_hash TEXT    NOT NULL,
    marca   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS intentos_ip_marca ON intentos (ip_hash, marca);
"""

_COLUMNAS: Final = (
    "id, clave, creada_en, nombre, empresa, email, celular, cantidad, tamano, manija, papel, "
    "logo, comentarios, acepta_promociones, consentimiento_at, consentimiento_version, "
    "estado_mail, estado_confirmacion, ip_hash"
)


class RepositorioSQLite:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as con:
            con.executescript(_ESQUEMA)

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self._ruta, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def guardar_si_nueva(self, registro: Registro) -> tuple[Registro, bool]:
        c = registro.cotizacion
        with closing(self._conectar()) as con, con:
            cursor = con.execute(
                "INSERT INTO cotizaciones (clave, creada_en, nombre, empresa, email, celular, "
                "cantidad, tamano, manija, papel, logo, comentarios, acepta_promociones, "
                "consentimiento_at, consentimiento_version, estado_mail, estado_confirmacion, "
                "ip_hash) VALUES (" + ", ".join(["?"] * 18) + ") "
                "ON CONFLICT (clave) DO NOTHING",
                (
                    registro.clave,
                    _iso(registro.creada_en),
                    c.nombre,
                    c.empresa,
                    c.email,
                    c.celular,
                    c.cantidad,
                    c.tamano,
                    c.manija,
                    c.papel,
                    c.logo,
                    c.comentarios,
                    int(c.acepta_promociones),
                    _iso(registro.consentimiento_at),
                    registro.consentimiento_version,
                    registro.estado_mail,
                    registro.estado_confirmacion,
                    registro.ip_hash,
                ),
            )
            insertada = cursor.rowcount == 1
            fila = con.execute(
                f"SELECT {_COLUMNAS} FROM cotizaciones WHERE clave = ?", (registro.clave,)
            ).fetchone()
        return _a_registro(fila), insertada

    def obtener_por_clave(self, clave: str) -> Registro | None:
        with closing(self._conectar()) as con:
            fila = con.execute(
                f"SELECT {_COLUMNAS} FROM cotizaciones WHERE clave = ?", (clave,)
            ).fetchone()
        return None if fila is None else _a_registro(fila)

    def actualizar_estado_mail(self, id: int, estado: EstadoMail) -> None:
        with closing(self._conectar()) as con, con:
            con.execute("UPDATE cotizaciones SET estado_mail = ? WHERE id = ?", (estado, id))

    def actualizar_estado_confirmacion(self, id: int, estado: EstadoConfirmacion) -> None:
        with closing(self._conectar()) as con, con:
            con.execute(
                "UPDATE cotizaciones SET estado_confirmacion = ? WHERE id = ?", (estado, id)
            )

    def registrar_intento_y_contar(self, ip_hash: str, momento: datetime, desde: datetime) -> int:
        """BEGIN IMMEDIATE toma el bloqueo de escritura antes de insertar y contar: dos procesos
        no pueden leer el mismo conteo y pasar los dos por encima del límite."""
        con = sqlite3.connect(self._ruta, timeout=10, isolation_level=None)
        con.row_factory = sqlite3.Row
        with closing(con):
            con.execute("BEGIN IMMEDIATE")
            try:
                con.execute(
                    "INSERT INTO intentos (ip_hash, marca) VALUES (?, ?)",
                    (ip_hash, int(momento.timestamp())),
                )
                fila = con.execute(
                    "SELECT COUNT(*) AS n FROM intentos WHERE ip_hash = ? AND marca >= ?",
                    (ip_hash, int(desde.timestamp())),
                ).fetchone()
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
        return int(fila["n"])


def _iso(momento: datetime) -> str:
    return momento.astimezone(UTC).isoformat()


def _a_registro(fila: sqlite3.Row) -> Registro:
    cotizacion = Cotizacion(
        nombre=fila["nombre"],
        empresa=fila["empresa"],
        email=fila["email"],
        celular=fila["celular"],
        cantidad=fila["cantidad"],
        tamano=fila["tamano"],
        manija=fila["manija"],
        papel=fila["papel"],
        logo=fila["logo"],
        comentarios=fila["comentarios"],
        acepta_promociones=bool(fila["acepta_promociones"]),
    )
    return Registro(
        id=fila["id"],
        clave=fila["clave"],
        cotizacion=cotizacion,
        creada_en=datetime.fromisoformat(fila["creada_en"]),
        consentimiento_at=datetime.fromisoformat(fila["consentimiento_at"]),
        consentimiento_version=fila["consentimiento_version"],
        ip_hash=fila["ip_hash"],
        estado_mail=cast(EstadoMail, fila["estado_mail"]),
        estado_confirmacion=cast(EstadoConfirmacion, fila["estado_confirmacion"]),
    )
