# SPDX-License-Identifier: AGPL-3.0-or-later
"""Repositorio de cotizaciones sobre SQLite. La base vive fuera de frontend/ (carpeta pública)."""

from __future__ import annotations

import functools
import json
import os
import sqlite3
import stat
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final, cast

from application.cotizaciones.modelos import (
    CANALES_ENTRADA,
    CanalEntrada,
    EstadoComercial,
    EstadoConfirmacion,
    EstadoMail,
    Registro,
)
from domain.cotizaciones.cotizacion import Cotizacion, LineaBolsa
from domain.cotizaciones.value_objects import Atribucion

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
        canal_entrada=_canal_entrada(fila["canal_entrada"]),
    )


def _canal_entrada(valor: str) -> CanalEntrada:
    """Un valor desconocido en la base es un error de datos: falla en vez de adivinar."""
    if valor not in CANALES_ENTRADA:
        raise ValueError(f"canal_entrada desconocido: {valor!r}")
    return valor
