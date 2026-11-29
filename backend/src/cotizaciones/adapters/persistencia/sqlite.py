"""Repositorio de cotizaciones sobre SQLite. La base vive fuera de frontend/ (carpeta pública)."""

from __future__ import annotations

import functools
import json
import os
import sqlite3
import stat
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final, Literal, cast

from cotizaciones.application.modelos import (
    EstadoComercial,
    EstadoConfirmacion,
    EstadoMail,
    Registro,
)
from cotizaciones.domain.atribucion import Atribucion
from cotizaciones.domain.cotizacion import Cotizacion, LineaBolsa
from cotizaciones.domain.exportes import dia_de_negocio
from cotizaciones.domain.retencion import PLAZO_DATOS_MESES, vencimientos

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
"""

_COLUMNAS: Final = (
    "id, clave, creada_en, nombre, empresa, email, celular, cantidad, tamano, manija, papel, "
    "logo, comentarios, acepta_promociones, consentimiento_at, consentimiento_version, "
    "estado_mail, estado_confirmacion, ip_hash, origen, bolsas, "
    "fuente, medio, campana, pagina_entrada, gclid, valor_estimado, "
    "estado_comercial, primera_respuesta_en, version_precios"
)


def _modo_privado(ruta: Path) -> None:
    """La base tiene datos personales: 0600 al crearla y al abrirla. Si ya existe con permisos
    abiertos (p. ej. 0644 de una instalación anterior), se corrige. El -wal y el -shm también, si
    existen. El -journal de SQLite toma los permisos de la base, así que sale 0600 solo.
    Decisión técnica: se corrige al abrir y no con un proceso aparte, porque cada arranque de la
    app pasa por aquí y no hace falta un paso manual de DevOps."""
    if not ruta.exists():
        os.close(os.open(ruta, os.O_WRONLY | os.O_CREAT, 0o600))
    for archivo in (ruta, ruta.with_name(ruta.name + "-wal"), ruta.with_name(ruta.name + "-shm")):
        # SQLite borra el -wal y el -shm al cerrar la última conexión. Otro proceso puede hacerlo
        # entre la comprobación y el stat: si el archivo ya no está, no hay nada que corregir.
        try:
            modo = archivo.stat().st_mode
            if stat.S_IMODE(modo) & 0o077:
                archivo.chmod(0o600)
        except FileNotFoundError:
            continue


def _directorio_privado(directorio: Path) -> None:
    """El directorio de la base también queda 0700, aunque ya existiera con permisos más abiertos
    (mkdir(mode=...) solo rige al crearlo). Solo se corrige si es del usuario del proceso: un
    directorio ajeno o compartido no se toca, y si el chmod no se permite, se sigue (la base
    misma ya es 0600)."""
    try:
        info = directorio.stat()
        if info.st_uid != getattr(os, "geteuid", lambda: info.st_uid)():
            return
        if stat.S_IMODE(info.st_mode) & 0o077:
            directorio.chmod(0o700)
    except OSError:
        return


# Escrituras que chocan con otra conexión: 3 intentos en total, con una espera corta entre ellos.
# Si se agotan, el error sube y la API responde 500 (el cliente puede reintentar).
_INTENTOS_BLOQUEO: Final = 3
_ESPERAS_BLOQUEO: Final = (0.05, 0.1)

# Reintentos de inicialización si dos procesos crean/migran la base simultáneamente.
_INTENTOS_INICIALIZACION: Final = 15
_ESPERA_INICIALIZACION: Final = 0.05


def _es_bloqueo(error: sqlite3.OperationalError) -> bool:
    texto = str(error).lower()
    return "locked" in texto or "busy" in texto


def _con_reintento_si_bloqueada[**P, R](metodo: Callable[P, R]) -> Callable[P, R]:
    """Repite la operación solo si SQLite reportó la base bloqueada. Cualquier otro error sube.
    Válido porque cada escritura es una sola transacción: si falla, no quedó nada a medias."""

    @functools.wraps(metodo)
    def envoltorio(*args: P.args, **kwargs: P.kwargs) -> R:
        for intento in range(_INTENTOS_BLOQUEO):
            try:
                return metodo(*args, **kwargs)
            except sqlite3.OperationalError as error:
                if not _es_bloqueo(error) or intento == _INTENTOS_BLOQUEO - 1:
                    raise
                time.sleep(_ESPERAS_BLOQUEO[intento])
        raise AssertionError("inalcanzable")

    return envoltorio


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
                    self._migrar(con, self._plazo_meses)
                return
            except sqlite3.OperationalError as error:
                if not _es_bloqueo(error) or intento == _INTENTOS_INICIALIZACION - 1:
                    raise
                time.sleep(_ESPERA_INICIALIZACION * (intento + 1))

    @staticmethod
    def _migrar(con: sqlite3.Connection, plazo_meses: int) -> None:
        # Dos workers pueden migrar a la vez. Columnas leídas y agregadas dentro de BEGIN IMMEDIATE:
        # el bloqueo se toma antes de leer; el segundo espera y ve que ya existen.
        if con.in_transaction:
            raise sqlite3.OperationalError("la migración necesita una conexión sin transacción")
        con.execute("BEGIN IMMEDIATE")
        try:
            RepositorioSQLite._agregar_columnas_faltantes(con, plazo_meses)
        except BaseException:
            con.execute("ROLLBACK")
            raise
        con.execute("COMMIT")

    @staticmethod
    def _agregar_columnas_faltantes(con: sqlite3.Connection, plazo_meses: int) -> None:
        existentes = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        nuevas = {
            "reclamo_mail_hasta": "TEXT",
            "reclamo_confirmacion_hasta": "TEXT",
            "intentos_mail": "INTEGER NOT NULL DEFAULT 0",
            "intentos_confirmacion": "INTEGER NOT NULL DEFAULT 0",
            "origen": "TEXT NOT NULL DEFAULT 'sin-marcar'",
            "bolsas": "TEXT NOT NULL DEFAULT ''",
            # Origen de la visita. Migración reversible: revertir es DROP COLUMN de estas cinco
            # columnas (SQLite 3.35 o superior). No borra filas: solo quita las columnas nuevas.
            "fuente": "TEXT NOT NULL DEFAULT ''",
            "medio": "TEXT NOT NULL DEFAULT ''",
            "campana": "TEXT NOT NULL DEFAULT ''",
            "pagina_entrada": "TEXT NOT NULL DEFAULT ''",
            "gclid": "TEXT NOT NULL DEFAULT ''",
            # Monto estimado en ARS sin IVA, como texto decimal (sin float). NULL sin precio.
            # Revertir es DROP COLUMN valor_estimado. No borra filas.
            "valor_estimado": "TEXT",
            # Versión de la lista de precios con la que se calculó el valor (ISO 9001: trazar
            # qué precio se cotizó y cuándo). Sin margen ni costos: solo origen, base, huella del
            # YAML y fecha de carga. Vacía en las filas anteriores. Revertir es DROP COLUMN
            # version_precios.
            "version_precios": "TEXT NOT NULL DEFAULT ''",
            # Plazos de retención (decisión del dueño, 23/11). `retencion_hasta` ya venía en el
            # esquema sin uso; `ip_hash_hasta` vence el hash de IP a los 90 días. `purgada_en`
            # marca la fila que el job ya anonimizó. Revertir es DROP COLUMN de estas tres.
            "retencion_hasta": "TEXT",
            "ip_hash_hasta": "TEXT",
            "purgada_en": "TEXT",
            # Seguimiento comercial (ISO 9001). Las filas anteriores quedan «nueva» por el DEFAULT:
            # no se reescribe ningún dato. Revertir es DROP COLUMN de estas dos; no borra filas.
            "estado_comercial": "TEXT NOT NULL DEFAULT 'nueva'",
            "primera_respuesta_en": "TEXT",
        }
        for columna, tipo in nuevas.items():
            if columna not in existentes:
                con.execute(f"ALTER TABLE cotizaciones ADD COLUMN {columna} {tipo}")
        RepositorioSQLite._completar_vencimientos(con, plazo_meses)

    @staticmethod
    def _completar_vencimientos(con: sqlite3.Connection, plazo_meses: int) -> None:
        """Filas anteriores al plazo: calcula los vencimientos desde su fecha de creación. Una
        fecha que no se puede leer se deja sin vencimiento (el job la informa, no la borra)."""
        pendientes = con.execute(
            "SELECT id, creada_en FROM cotizaciones "
            "WHERE retencion_hasta IS NULL OR ip_hash_hasta IS NULL"
        ).fetchall()
        for id_, creada_en in pendientes:
            try:
                creada = datetime.fromisoformat(creada_en)
            except (TypeError, ValueError):
                continue
            datos, ip = vencimientos(creada, plazo_meses)
            con.execute(
                "UPDATE cotizaciones SET "
                "retencion_hasta = COALESCE(retencion_hasta, ?), "
                "ip_hash_hasta = COALESCE(ip_hash_hasta, ?) WHERE id = ?",
                (_iso_fijo(datos), _iso_fijo(ip), id_),
            )

    def _conectar(self, aislado: bool = False) -> sqlite3.Connection:
        con = sqlite3.connect(
            self._ruta,
            timeout=self._espera_ms / 1000,
            isolation_level=None if aislado else "DEFERRED",
        )
        con.execute(f"PRAGMA busy_timeout={int(self._espera_ms)}")
        con.row_factory = sqlite3.Row
        return con

    @_con_reintento_si_bloqueada
    def guardar_si_nueva(self, registro: Registro) -> tuple[Registro, bool]:
        c = registro.cotizacion
        vence_datos, vence_ip = vencimientos(registro.creada_en, self._plazo_meses)
        with closing(self._conectar()) as con, con:
            cursor = con.execute(
                "INSERT INTO cotizaciones (clave, creada_en, nombre, empresa, email, celular, "
                "cantidad, tamano, manija, papel, logo, comentarios, acepta_promociones, "
                "consentimiento_at, consentimiento_version, estado_mail, estado_confirmacion, "
                "ip_hash, origen, bolsas, fuente, medio, campana, pagina_entrada, gclid, "
                "valor_estimado, retencion_hasta, ip_hash_hasta, version_precios) "
                "VALUES (" + ", ".join(["?"] * 29) + ") "
                "ON CONFLICT (clave) DO NOTHING",
                (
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


def _iso_fijo(momento: datetime) -> str:
    """ISO con microsegundos siempre: el orden de texto coincide con el orden temporal."""
    return momento.astimezone(UTC).isoformat(timespec="microseconds")


def _iso(momento: datetime) -> str:
    return momento.astimezone(UTC).isoformat()


def _bolsas_a_json(bolsas: tuple[LineaBolsa, ...]) -> str:
    return json.dumps([asdict(linea) for linea in bolsas], ensure_ascii=False)


def _bolsas_de_fila(fila: sqlite3.Row) -> tuple[LineaBolsa, ...]:
    """Detalle del pedido. Una fila anterior a la columna `bolsas` tiene una sola línea."""
    if fila["bolsas"]:
        return tuple(LineaBolsa(**linea) for linea in json.loads(fila["bolsas"]))
    return (
        LineaBolsa(
            papel=fila["papel"],
            manija=fila["manija"],
            medida=fila["tamano"],
            logo=fila["logo"],
            cantidad=fila["cantidad"],
        ),
    )


def _a_registro(fila: sqlite3.Row) -> Registro:
    cotizacion = Cotizacion(
        nombre=fila["nombre"],
        empresa=fila["empresa"],
        email=fila["email"],
        celular=fila["celular"],
        bolsas=_bolsas_de_fila(fila),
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
        origen=fila["origen"],
        atribucion=Atribucion(
            fuente=fila["fuente"],
            medio=fila["medio"],
            campana=fila["campana"],
            pagina_entrada=fila["pagina_entrada"],
            gclid=fila["gclid"],
        ),
        valor_estimado=None if fila["valor_estimado"] is None else Decimal(fila["valor_estimado"]),
        version_precios=fila["version_precios"],
        estado_comercial=cast(EstadoComercial, fila["estado_comercial"]),
        primera_respuesta_en=(
            None
            if fila["primera_respuesta_en"] is None
            else datetime.fromisoformat(fila["primera_respuesta_en"])
        ),
    )
