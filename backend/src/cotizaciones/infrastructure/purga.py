"""Purga de datos personales de las cotizaciones vencidos (decisión del dueño, 23/11/2026).

- Datos personales (nombre, empresa, correo, celular, mensaje y pedido) al vencer `retencion_hasta`:
  la fila se ANONIMIZA. No se borra: conserva fecha, estado, origen, atribución y valor, así que los
  conteos del export no cambian. La clave pasa a `purgada-<id>`.
- Hash de IP al vencer `ip_hash_hasta` (90 días): la columna se vacía.
- Intentos de límite por IP de más de 90 días: se borran.

Funciones puras de acceso a la base, sin reloj ni argumentos de línea de comando. Las usa el comando
`cotizaciones.infrastructure.retencion`.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cotizaciones.domain.retencion import PLAZO_IP, vencimientos

CAMPOS_PERSONALES = ("nombre", "empresa", "email", "celular", "comentarios", "bolsas")


@dataclass(frozen=True, slots=True)
class ConteosBase:
    anonimizadas: int
    ips_vaciadas: int
    intentos_borrados: int
    sin_fecha: int


def _fecha(texto: str | None) -> datetime | None:
    if texto is None or texto == "":
        return None
    try:
        return _utc(datetime.fromisoformat(texto))
    except ValueError:
        return None


def purgar_base(ruta_db: Path, ahora: datetime, plazo_meses: int, simular: bool) -> ConteosBase:
    """Anonimiza los datos vencidos, vacía los hashes de IP vencidos y borra los intentos viejos.
    Solo cuenta si `simular`. Una fila con fecha ilegible no se toca: se informa en `sin_fecha`."""
    ahora = _utc(ahora)
    if simular:
        con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    else:
        con = sqlite3.connect(ruta_db, timeout=10)
    try:
        filas = con.execute(
            "SELECT id, creada_en, retencion_hasta, ip_hash_hasta, ip_hash, purgada_en "
            "FROM cotizaciones"
        ).fetchall()
        personales: list[int] = []
        ips: list[int] = []
        sin_fecha = 0
        for id_, creada_en, retencion, ip_hasta, ip_hash, purgada in filas:
            creada = _fecha(creada_en)
            if creada is None:
                sin_fecha += 1
                continue
            vence_datos, vence_ip = vencimientos(creada, plazo_meses)
            datos_hasta = _fecha(retencion) or vence_datos
            ip_vence = _fecha(ip_hasta) or vence_ip
            if purgada is None and datos_hasta <= ahora:
                personales.append(id_)
            elif ip_hash and ip_vence <= ahora:
                ips.append(id_)
        corte_intentos = ahora - PLAZO_IP
        intentos = con.execute(
            "SELECT COUNT(*) FROM intentos WHERE marca < ?", (int(corte_intentos.timestamp()),)
        ).fetchone()[0]
        if not simular:
            _aplicar(con, personales, ips, ahora, corte_intentos)
    finally:
        con.close()
    return ConteosBase(len(personales), len(ips), int(intentos), sin_fecha)


def _aplicar(
    con: sqlite3.Connection,
    personales: list[int],
    ips: list[int],
    ahora: datetime,
    corte_intentos: datetime,
) -> None:
    con.execute("PRAGMA secure_delete = ON")
    marca = ahora.isoformat(timespec="microseconds")
    asignaciones = ", ".join(f"{campo} = ''" for campo in CAMPOS_PERSONALES)
    with con:
        for id_ in personales:
            con.execute(
                f"UPDATE cotizaciones SET {asignaciones}, ip_hash = '', "
                "clave = 'purgada-' || id, purgada_en = ? WHERE id = ?",
                (marca, id_),
            )
        for id_ in ips:
            con.execute("UPDATE cotizaciones SET ip_hash = '' WHERE id = ?", (id_,))
        con.execute("DELETE FROM intentos WHERE marca < ?", (int(corte_intentos.timestamp()),))
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _utc(momento: datetime) -> datetime:
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)
