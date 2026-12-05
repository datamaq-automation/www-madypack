"""Conversaciones del asistente sobre SQLite (SPEC 20). Misma base que las cotizaciones.

Tablas nuevas y aditivas: `asistente_conversaciones` y `asistente_no_entendidos`. Revertir es
DROP TABLE de las dos; no toca `cotizaciones`. Ninguna guarda texto libre del cliente asociado a
una conversación: la conversación lleva estado y valores del catálogo, y los mensajes no
entendidos van enmascarados y sin id. Cada fila lleva `retencion_hasta` (SPEC 14) y `purgar`
borra las vencidas.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from domain.asistente.dialogo import Conversacion
from domain.asistente.gramatica import Slots

_ESQUEMA: Final = """
CREATE TABLE IF NOT EXISTS asistente_conversaciones (
    id                TEXT PRIMARY KEY,
    estado            TEXT NOT NULL,
    slots             TEXT NOT NULL,
    fallos            INTEGER NOT NULL,
    precio            TEXT,
    motivo_derivacion TEXT,
    creada_en         TEXT NOT NULL,
    actualizada_en    TEXT NOT NULL,
    retencion_hasta   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asistente_no_entendidos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    texto           TEXT NOT NULL,
    creado_en       TEXT NOT NULL,
    retencion_hasta TEXT NOT NULL
);
"""


class RepositorioConversacionesSQLite:
    """`vence` da la fecha de retención de una fila creada en ese momento (la arma la
    composición con el plazo configurado)."""

    def __init__(self, ruta: Path, vence: Callable[[datetime], datetime]) -> None:
        self._ruta = ruta
        self._vence = vence
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conectar()) as con, con:
            con.executescript(_ESQUEMA)

    def guardar(self, id: str, conversacion: Conversacion, momento: datetime) -> None:
        ahora = momento.isoformat()
        with closing(self._conectar()) as con, con:
            con.execute(
                "INSERT INTO asistente_conversaciones (id, estado, slots, fallos, precio, "
                "motivo_derivacion, creada_en, actualizada_en, retencion_hasta) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                "estado = excluded.estado, slots = excluded.slots, fallos = excluded.fallos, "
                "precio = excluded.precio, motivo_derivacion = excluded.motivo_derivacion, "
                "actualizada_en = excluded.actualizada_en",
                (
                    id,
                    conversacion.estado,
                    json.dumps(asdict(conversacion.slots), ensure_ascii=False, sort_keys=True),
                    conversacion.fallos,
                    None if conversacion.precio is None else str(conversacion.precio),
                    conversacion.motivo_derivacion,
                    ahora,
                    ahora,
                    self._vence(momento).isoformat(),
                ),
            )

    def obtener(self, id: str) -> Conversacion | None:
        with closing(self._conectar()) as con:
            fila = con.execute(
                "SELECT estado, slots, fallos, precio, motivo_derivacion "
                "FROM asistente_conversaciones WHERE id = ?",
                (id,),
            ).fetchone()
        if fila is None:
            return None
        estado, slots, fallos, precio, motivo = fila
        return Conversacion(
            estado=str(estado),
            slots=_slots(json.loads(slots)),
            fallos=int(fallos),
            precio=None if precio is None else Decimal(precio),
            motivo_derivacion=None if motivo is None else str(motivo),
        )

    def registrar_no_entendido(self, texto: str, momento: datetime) -> None:
        with closing(self._conectar()) as con, con:
            con.execute(
                "INSERT INTO asistente_no_entendidos (texto, creado_en, retencion_hasta) "
                "VALUES (?, ?, ?)",
                (texto, momento.isoformat(), self._vence(momento).isoformat()),
            )

    def purgar(self, momento: datetime) -> int:
        """Borra las filas con la retención vencida. Devuelve cuántas borró."""
        corte = momento.isoformat()
        with closing(self._conectar()) as con, con:
            borradas = 0
            for tabla in ("asistente_conversaciones", "asistente_no_entendidos"):
                cursor = con.execute(f"DELETE FROM {tabla} WHERE retencion_hasta < ?", (corte,))
                borradas += cursor.rowcount
        return borradas

    def _conectar(self) -> sqlite3.Connection:
        return sqlite3.connect(self._ruta, timeout=5)


def _slots(datos: dict[str, Any]) -> Slots:
    datos["conflictos"] = tuple(datos.get("conflictos", ()))
    return Slots(**datos)
