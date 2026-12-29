# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/purga.py
"""Purga de las cotizaciones vencidas (SPEC 14: 12 meses; la política promete eliminación).

- Al vencer `retencion_hasta` la fila se BORRA, con `secure_delete` y el `-wal` truncado, para que
  el dato no quede en el archivo. Alternativa descartada (anonimizar y conservar la fila): exigiría
  cambiar el texto de la política de privacidad; ver el Issue #11.
- Hash de IP al vencer `ip_hash_hasta` (90 días): la columna se vacía.
- Intentos de límite por IP de más de 90 días: se borran.
- Asistente (SPEC 20): las filas de `asistente_conversaciones` y `asistente_no_entendidos` con
  `retencion_hasta` vencido se borran. Una base sin esas tablas (anterior al asistente) no cuenta.
- Estado de Chatwoot (T9): estado del bot e ids que atendió, a los 7 días; vínculos y pendientes, al
  plazo de datos. Ver `infrastructure.sqlite.repositories.chatwoot.purgar_estado_chatwoot`.

Funciones puras de acceso a la base, sin reloj ni argumentos de línea de comando. Las usa el comando
`infrastructure.cli.retencion`.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.application.cotizaciones.dtos.retencion import CalcularVencimientosRequest
from src.application.cotizaciones.use_cases.calcular_vencimientos import CalcularVencimientosUseCase
from src.domain.cotizaciones.value_objects import PLAZO_IP
from src.infrastructure.sqlite.repositories.chatwoot import purgar_estado_chatwoot


@dataclass(frozen=True, slots=True)
class ConteosBase:
    borradas: int
    ips_vaciadas: int
    intentos_borrados: int
    sin_fecha: int
    asistente_borradas: int = 0
    chatwoot_borradas: int = 0


def _fecha(texto: str | None) -> datetime | None:
    if texto is None or texto == "":
        return None
    try:
        return _utc(datetime.fromisoformat(texto))
    except ValueError:
        return None


def purgar_base(ruta_db: Path, ahora: datetime, plazo_meses: int, simular: bool) -> ConteosBase:
    """Borra las cotizaciones vencidas, vacía los hashes de IP vencidos y borra los intentos viejos.
    Solo cuenta si `simular`. Una fila con fecha ilegible no se toca: se informa en `sin_fecha`."""
    ahora = _utc(ahora)
    if simular:
        con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    else:
        con = sqlite3.connect(ruta_db, timeout=10)
    try:
        filas = con.execute(
            "SELECT id, creada_en, retencion_hasta, ip_hash_hasta, ip_hash FROM cotizaciones"
        ).fetchall()
        vencidas, ips, sin_fecha = _clasificar(filas, ahora, plazo_meses)
        corte_intentos = ahora - PLAZO_IP
        intentos = con.execute(
            "SELECT COUNT(*) FROM intentos WHERE marca < ?", (int(corte_intentos.timestamp()),)
        ).fetchone()[0]
        asistente = _vencidas_del_asistente(con, ahora)
        if not simular:
            _aplicar(con, vencidas, ips, corte_intentos, asistente)
    finally:
        con.close()
    total_asistente = sum(len(ids) for ids in asistente.values())
    corte_datos = (
        CalcularVencimientosUseCase()
        .execute(CalcularVencimientosRequest(momento=ahora, meses_desplazamiento=-plazo_meses))
        .fecha_desplazada
    )
    chatwoot = purgar_estado_chatwoot(ruta_db, ahora, corte_datos, simular=simular)
    return ConteosBase(len(vencidas), len(ips), int(intentos), sin_fecha, total_asistente, chatwoot)


TABLAS_ASISTENTE = ("asistente_conversaciones", "asistente_no_entendidos")


def _vencidas_del_asistente(con: sqlite3.Connection, ahora: datetime) -> dict[str, list[object]]:
    """Claves de las filas vencidas por tabla. Una fecha ilegible no se toca."""
    existentes = {
        fila[0] for fila in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    vencidas: dict[str, list[object]] = {}
    for tabla in TABLAS_ASISTENTE:
        if tabla not in existentes:
            continue
        filas = con.execute(f"SELECT id, retencion_hasta FROM {tabla}").fetchall()
        vencidas[tabla] = [
            id_ for id_, hasta in filas if (fecha := _fecha(hasta)) is not None and fecha <= ahora
        ]
    return vencidas


def _clasificar(
    filas: list[tuple[int, str | None, str | None, str | None, str | None]],
    ahora: datetime,
    plazo_meses: int,
) -> tuple[list[int], list[int], int]:
    """Ids vencidos (datos) y con IP vencida, y la cantidad de filas con fecha ilegible."""
    vencidas: list[int] = []
    ips: list[int] = []
    sin_fecha = 0
    for id_, creada_en, retencion, ip_hasta, ip_hash in filas:
        creada = _fecha(creada_en)
        if creada is None:
            sin_fecha += 1
            continue
        res_v = CalcularVencimientosUseCase().execute(
            CalcularVencimientosRequest(momento=creada, plazo_meses=plazo_meses)
        )
        vence_datos = res_v.vencimiento_datos or creada
        vence_ip = res_v.vencimiento_ip or creada
        datos_hasta = _fecha(retencion) or vence_datos
        ip_vence = _fecha(ip_hasta) or vence_ip
        if datos_hasta <= ahora:
            vencidas.append(id_)
        elif ip_hash and ip_vence <= ahora:
            ips.append(id_)
    return vencidas, ips, sin_fecha


def _aplicar(
    con: sqlite3.Connection,
    vencidas: list[int],
    ips: list[int],
    corte_intentos: datetime,
    asistente: dict[str, list[object]],
) -> None:
    con.execute("PRAGMA secure_delete = ON")
    with con:
        for tabla, ids in asistente.items():
            con.executemany(f"DELETE FROM {tabla} WHERE id = ?", [(i,) for i in ids])
        con.executemany("DELETE FROM cotizaciones WHERE id = ?", [(i,) for i in vencidas])
        for id_ in ips:
            con.execute("UPDATE cotizaciones SET ip_hash = '' WHERE id = ?", (id_,))
        con.execute("DELETE FROM intentos WHERE marca < ?", (int(corte_intentos.timestamp()),))
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _utc(momento: datetime) -> datetime:
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)
