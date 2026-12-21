# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/sqlite/models/esquema.py
"""Repositorio de cotizaciones sobre SQLite. La base vive fuera de frontend/ (carpeta pública)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from src.domain.cotizaciones.services import vencimientos
from src.infrastructure.sqlite.models.utiles import (
    _iso_fijo,
)


def migrar(con: sqlite3.Connection, plazo_meses: int) -> None:
    # Dos workers pueden migrar a la vez. Columnas leídas y agregadas dentro de BEGIN IMMEDIATE:
    # el bloqueo se toma antes de leer; el segundo espera y ve que ya existen.
    if con.in_transaction:
        raise sqlite3.OperationalError("la migración necesita una conexión sin transacción")
    con.execute("BEGIN IMMEDIATE")
    try:
        agregar_columnas_faltantes(con, plazo_meses)
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def agregar_columnas_faltantes(con: sqlite3.Connection, plazo_meses: int) -> None:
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
        # Canal de entrada (SPEC 20). Las filas anteriores quedan «formulario» por el DEFAULT: no
        # se reescribe ningún dato. Revertir es DROP COLUMN canal_entrada; no borra filas.
        "canal_entrada": "TEXT NOT NULL DEFAULT 'formulario'",
    }
    for columna, tipo in nuevas.items():
        if columna not in existentes:
            con.execute(f"ALTER TABLE cotizaciones ADD COLUMN {columna} {tipo}")
    asegurar_indices(con)
    completar_vencimientos(con, plazo_meses)


def asegurar_indices(con: sqlite3.Connection) -> None:
    """Índices para consultas frecuentes de tope por email y listado de reenviables (#205)."""
    con.execute(
        "CREATE INDEX IF NOT EXISTS cotizaciones_email_creada "
        "ON cotizaciones (LOWER(email), creada_en)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS cotizaciones_estado_mail ON cotizaciones (estado_mail, id)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS cotizaciones_estado_confirmacion "
        "ON cotizaciones (estado_mail, estado_confirmacion, id)"
    )


def completar_vencimientos(con: sqlite3.Connection, plazo_meses: int) -> None:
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
