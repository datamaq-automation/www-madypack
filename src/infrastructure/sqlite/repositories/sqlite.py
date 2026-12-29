# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/repositories/sqlite.py
"""Repositorio de cotizaciones sobre SQLite. La base vive fuera de frontend/ (carpeta pública)."""

from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final, Literal

from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.services import dia_de_negocio, vencimientos
from src.domain.cotizaciones.value_objects import PLAZO_DATOS_MESES
from src.infrastructure.sqlite.models import esquema
from src.infrastructure.sqlite.models.utiles import (
    _a_registro,
    _bolsas_a_json,
    _con_reintento_si_bloqueada,
    _directorio_privado,
    _es_bloqueo,
    _iso,
    _iso_fijo,
    _modo_privado,
)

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
    retencion_hasta        TEXT,
    reclamo_mail_hasta     TEXT,
    reclamo_confirmacion_hasta TEXT,
    intentos_mail          INTEGER NOT NULL DEFAULT 0,
    intentos_confirmacion  INTEGER NOT NULL DEFAULT 0,
    origen                 TEXT    NOT NULL DEFAULT 'sin-marcar',
    bolsas                 TEXT    NOT NULL DEFAULT '',
    fuente                 TEXT    NOT NULL DEFAULT '',
    medio                  TEXT    NOT NULL DEFAULT '',
    campana                TEXT    NOT NULL DEFAULT '',
    pagina_entrada         TEXT    NOT NULL DEFAULT '',
    gclid                  TEXT    NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS intentos (
    ip_hash TEXT    NOT NULL,
    marca   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS intentos_ip_marca ON intentos (ip_hash, marca);
CREATE TABLE IF NOT EXISTS rechazos (
    dia      TEXT    NOT NULL,
    motivo   TEXT    NOT NULL,
    cantidad INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dia, motivo)
);
CREATE TABLE IF NOT EXISTS clics_whatsapp (
    dia      TEXT    NOT NULL,
    canal    TEXT    NOT NULL,
    cantidad INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dia, canal)
);
"""

_COLUMNAS: Final = (
    "id, clave, creada_en, nombre, empresa, email, celular, cantidad, tamano, manija, papel, "
    "logo, comentarios, acepta_promociones, consentimiento_at, consentimiento_version, "
    "estado_mail, estado_confirmacion, ip_hash, origen, bolsas, "
    "fuente, medio, campana, pagina_entrada, gclid, valor_estimado, "
    "estado_comercial, primera_respuesta_en, version_precios, canal_entrada"
)
_SELECT_POR_CLAVE: Final = f"SELECT {_COLUMNAS} FROM cotizaciones WHERE clave = ?"
_INSERTAR: Final = (
    "INSERT INTO cotizaciones (clave, creada_en, nombre, empresa, email, celular, "
    "cantidad, tamano, manija, papel, logo, comentarios, acepta_promociones, "
    "consentimiento_at, consentimiento_version, estado_mail, estado_confirmacion, "
    "ip_hash, origen, bolsas, fuente, medio, campana, pagina_entrada, gclid, "
    "valor_estimado, retencion_hasta, ip_hash_hasta, version_precios, canal_entrada) "
    "VALUES (" + ", ".join(["?"] * 30) + ") "
    "ON CONFLICT (clave) DO NOTHING"
)


def _valores(registro: Registro, plazo_meses: int) -> tuple[object, ...]:
    """Los valores de `_INSERTAR`, en el mismo orden que sus columnas."""
    c = registro.cotizacion
    vence_datos, vence_ip = vencimientos(registro.creada_en, plazo_meses)
    return (
        registro.clave,
        _iso(registro.creada_en),
        c.nombre,
        c.empresa,
        c.email,
        c.celular,
        # Las columnas de una sola bolsa quedan por las filas anteriores al pedido
        # con varias líneas: `cantidad` guarda el total y el detalle va en `bolsas`.
        c.total,
        "",
        "",
        "",
        "",
        c.comentarios,
        int(c.acepta_promociones),
        _iso(registro.consentimiento_at),
        registro.consentimiento_version,
        registro.estado_mail,
        registro.estado_confirmacion,
        registro.ip_hash,
        registro.origen,
        _bolsas_a_json(c.bolsas),
        registro.atribucion.fuente,
        registro.atribucion.medio,
        registro.atribucion.campana,
        registro.atribucion.pagina_entrada,
        registro.atribucion.gclid,
        None if registro.valor_estimado is None else str(registro.valor_estimado),
        _iso_fijo(vence_datos),
        _iso_fijo(vence_ip),
        registro.version_precios,
        registro.canal_entrada,
    )


_INTENTOS_INICIALIZACION: Final = 15
_ESPERA_INICIALIZACION: Final = 0.05


class RepositorioSQLite:
    def __init__(
        self, ruta: Path, espera_ms: int = 10_000, plazo_datos_meses: int = PLAZO_DATOS_MESES
    ) -> None:
        self._ruta = ruta
        self._espera_ms = espera_ms
        self._plazo_meses = plazo_datos_meses
        ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _directorio_privado(ruta.parent)
        _modo_privado(ruta)
        self._inicializar()

    def _inicializar(self) -> None:
        for intento in range(_INTENTOS_INICIALIZACION):
            try:
                with self._conectar() as con:
                    # WAL persiste en el archivo: lectores y escritor no se bloquean entre sí.
                    con.execute("PRAGMA journal_mode=WAL")
                    con.executescript(_ESQUEMA)
                    esquema.migrar(con, self._plazo_meses)
                return
            except sqlite3.OperationalError as error:
                if not _es_bloqueo(error) or intento == _INTENTOS_INICIALIZACION - 1:
                    raise
                time.sleep(_ESPERA_INICIALIZACION * (intento + 1))

    def _conectar(self, aislado: bool = False) -> sqlite3.Connection:
        con = sqlite3.connect(
            self._ruta,
            timeout=self._espera_ms / 1000,
            isolation_level=None if aislado else "DEFERRED",
        )
        con.execute(f"PRAGMA busy_timeout={int(self._espera_ms)}")
        # En WAL, synchronous=NORMAL es seguro ante caídas de la app y evita fsync por transacción.
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA temp_store=MEMORY")
        con.row_factory = sqlite3.Row
        return con

    @_con_reintento_si_bloqueada
    def guardar_si_nueva(
        self,
        registro: Registro,
        *,
        claves_vecinas: tuple[str, ...] = (),
        ventana: timedelta = timedelta(0),
    ) -> tuple[Registro, bool]:
        """BEGIN IMMEDIATE toma el bloqueo de escritura antes de buscar: dos procesos con el mismo
        pedido, a cada lado de un cambio de tramo, no pueden guardarlo los dos."""
        with closing(self._conectar(aislado=True)) as con, con:
            con.execute("BEGIN IMMEDIATE")
            for clave in claves_vecinas:
                fila = con.execute(_SELECT_POR_CLAVE, (clave,)).fetchone()
                if fila is not None:
                    vecina = _a_registro(fila)
                    if abs(registro.creada_en - vecina.creada_en) < ventana:
                        return vecina, False
            cursor = con.execute(_INSERTAR, _valores(registro, self._plazo_meses))
            insertada = cursor.rowcount == 1
            fila = con.execute(_SELECT_POR_CLAVE, (registro.clave,)).fetchone()
        return _a_registro(fila), insertada

    def obtener_por_clave(self, clave: str) -> Registro | None:
        with closing(self._conectar()) as con:
            fila = con.execute(_SELECT_POR_CLAVE, (clave,)).fetchone()
        return None if fila is None else _a_registro(fila)

    @_con_reintento_si_bloqueada
    def reclamar(self, id: int, tipo: TipoEnvio, hasta: datetime, ahora: datetime) -> bool:
        """Toma el derecho a enviar ese mail. Atómico: solo un proceso gana el reclamo. Un reclamo
        vencido (proceso caído) se puede volver a tomar. Solo aplica si el envío está pendiente y,
        para la confirmación, si el mail a MadyPack ya salió."""
        columna = _COLUMNA_RECLAMO[tipo]
        if tipo == "mail":
            condicion = "estado_mail = 'pendiente'"
        else:
            condicion = (
                "estado_mail = 'enviado' AND estado_confirmacion IN ('pendiente', 'fallida')"
            )
        con = sqlite3.connect(self._ruta, timeout=10, isolation_level=None)
        with closing(con):
            cursor = con.execute(
                f"UPDATE cotizaciones SET {columna} = ? "
                f"WHERE id = ? AND {condicion} "
                f"AND ({columna} IS NULL OR {columna} < ?)",
                (_iso_fijo(hasta), id, _iso_fijo(ahora)),
            )
            return cursor.rowcount == 1

    @_con_reintento_si_bloqueada
    def terminar(self, id: int, tipo: TipoEnvio, exito: bool) -> None:
        """Cierra el reclamo. Éxito: estado enviado. Fallo: el envío sigue pendiente (mail) o
        fallida (confirmación) y suma un intento."""
        columna = _COLUMNA_RECLAMO[tipo]
        intentos = _COLUMNA_INTENTOS[tipo]
        with closing(self._conectar()) as con, con:
            if tipo == "mail":
                if exito:
                    con.execute(
                        f"UPDATE cotizaciones SET estado_mail = 'enviado', {columna} = NULL "
                        "WHERE id = ?",
                        (id,),
                    )
                else:
                    con.execute(
                        f"UPDATE cotizaciones SET {columna} = NULL, {intentos} = {intentos} + 1 "
                        "WHERE id = ?",
                        (id,),
                    )
            elif exito:
                con.execute(
                    f"UPDATE cotizaciones SET estado_confirmacion = 'enviada', {columna} = NULL "
                    "WHERE id = ?",
                    (id,),
                )
            else:
                con.execute(
                    f"UPDATE cotizaciones SET estado_confirmacion = 'fallida', {columna} = NULL, "
                    f"{intentos} = {intentos} + 1 WHERE id = ?",
                    (id,),
                )

    def listar_reenviables(self, tipo: TipoEnvio, limite: int) -> list[int]:
        """Ids de cotizaciones con ese envío pendiente o fallido, los más viejos primero."""
        if tipo == "mail":
            condicion = "estado_mail = 'pendiente'"
        else:
            condicion = (
                "estado_mail = 'enviado' AND estado_confirmacion IN ('pendiente', 'fallida')"
            )
        with closing(self._conectar()) as con:
            filas = con.execute(
                f"SELECT id FROM cotizaciones WHERE {condicion} ORDER BY id LIMIT ?", (limite,)
            ).fetchall()
        return [int(fila["id"]) for fila in filas]

    def obtener(self, id: int) -> Registro | None:
        with closing(self._conectar()) as con:
            fila = con.execute(
                f"SELECT {_COLUMNAS} FROM cotizaciones WHERE id = ?", (id,)
            ).fetchone()
        return None if fila is None else _a_registro(fila)

    def contar_cotizaciones_de(self, email: str, desde: datetime) -> int:
        with closing(self._conectar()) as con:
            fila = con.execute(
                "SELECT COUNT(*) AS n FROM cotizaciones WHERE LOWER(email) = LOWER(?) "
                "AND creada_en >= ?",
                (email, _iso(desde)),
            ).fetchone()
        return int(fila["n"])

    @_con_reintento_si_bloqueada
    def contar_rechazo(self, motivo: str, momento: datetime) -> None:
        dia = dia_de_negocio(momento).isoformat()
        with closing(self._conectar()) as con, con:
            con.execute(
                "INSERT INTO rechazos (dia, motivo, cantidad) VALUES (?, ?, 1) "
                "ON CONFLICT (dia, motivo) DO UPDATE SET cantidad = cantidad + 1",
                (dia, motivo),
            )

    @_con_reintento_si_bloqueada
    def contar_clic_whatsapp(self, canal: str, momento: datetime) -> None:
        dia = dia_de_negocio(momento).isoformat()
        with closing(self._conectar()) as con, con:
            con.execute(
                "INSERT INTO clics_whatsapp (dia, canal, cantidad) VALUES (?, ?, 1) "
                "ON CONFLICT (dia, canal) DO UPDATE SET cantidad = cantidad + 1",
                (dia, canal),
            )

    def contar_intentos(self, ip_hash: str, desde: datetime) -> int:
        with closing(self._conectar()) as con:
            fila = con.execute(
                "SELECT COUNT(*) AS n FROM intentos WHERE ip_hash = ? AND marca >= ?",
                (ip_hash, int(desde.timestamp())),
            ).fetchone()
        return int(fila["n"])

    def primera_marca_en_ventana(self, ip_hash: str, desde: datetime) -> int | None:
        with closing(self._conectar()) as con:
            fila = con.execute(
                "SELECT MIN(marca) AS m FROM intentos WHERE ip_hash = ? AND marca >= ?",
                (ip_hash, int(desde.timestamp())),
            ).fetchone()
        return None if fila["m"] is None else int(fila["m"])

    @_con_reintento_si_bloqueada
    def registrar_intento_y_contar(self, ip_hash: str, momento: datetime, desde: datetime) -> int:
        """BEGIN IMMEDIATE toma el bloqueo de escritura antes de insertar y contar: dos procesos
        no pueden leer el mismo conteo y pasar los dos por encima del límite."""
        with closing(self._conectar(aislado=True)) as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                # Purga: las marcas fuera de la ventana ya no cuentan para ninguna IP.
                con.execute("DELETE FROM intentos WHERE marca < ?", (int(desde.timestamp()),))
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


TipoEnvio = Literal["mail", "confirmacion"]
_COLUMNA_RECLAMO: Final = {
    "mail": "reclamo_mail_hasta",
    "confirmacion": "reclamo_confirmacion_hasta",
}
_COLUMNA_INTENTOS: Final = {"mail": "intentos_mail", "confirmacion": "intentos_confirmacion"}
