# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_retencion_base.py
"""Retención sobre la base: cotizaciones vencidas, hash de IP a 90 días e intentos viejos.

Datos sintéticos en una base temporal. Se usa la API actual: aplicar_retencion y purga.purgar_base.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.cli import retencion
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)
PLAZO = 12


def _base(tmp_path: Path) -> Path:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    return ruta


def _cotizacion(
    con: sqlite3.Connection, clave: str, creada_en: str, ip_hash: str, ip_hash_hasta: str | None
) -> None:
    """Fila sintética con todas las columnas obligatorias. Sin datos reales."""
    columnas = (
        "clave, creada_en, nombre, empresa, email, celular, cantidad, tamano, manija, papel, logo, "
        "comentarios, acepta_promociones, consentimiento_at, consentimiento_version, estado_mail, "
        "estado_confirmacion, ip_hash, ip_hash_hasta"
    )
    fijos = "'SIMULADO', 'SIMULADO', 'sim@example.com', '0', 1000, 'M', 'SML', 'K', 'NO', '', 0"
    con.execute(
        f"INSERT INTO cotizaciones ({columnas}) "
        f"VALUES (?, ?, {fijos}, ?, 'v1', 'pendiente', 'no_aplica', ?, ?)",
        (clave, creada_en, creada_en, ip_hash, ip_hash_hasta),
    )


def _sembrar(ruta: Path) -> None:
    con = sqlite3.connect(ruta)
    with con:
        # vencida: creada hace más de 12 meses (los datos vencieron)
        _cotizacion(
            con, "vieja", "2027-01-01T10:00:00+00:00", "hash-viejo", "2027-04-01T10:00:00+00:00"
        )
        # vigente: creada en octubre de 2028, IP vigente
        _cotizacion(
            con, "nueva", "2028-10-01T10:00:00+00:00", "hash-vigente", "2028-12-30T10:00:00+00:00"
        )
        # datos vigentes, IP vencida: se vacía el hash pero la fila queda
        _cotizacion(
            con, "ip-vencida", "2028-08-01T10:00:00+00:00", "hash-ip", "2028-10-30T10:00:00+00:00"
        )
        # fecha ilegible: no se toca, se informa
        _cotizacion(con, "rota", "no-es-fecha", "hash-rota", None)
        con.executemany(
            "INSERT INTO intentos (ip_hash, marca) VALUES (?, ?)",
            [
                ("viejo", int(datetime(2028, 1, 1, tzinfo=UTC).timestamp())),
                ("reciente", int(datetime(2028, 11, 1, tzinfo=UTC).timestamp())),
            ],
        )
    con.close()


def _estado(ruta: Path) -> tuple[set[str], dict[str, str], int]:
    con = sqlite3.connect(ruta)
    claves = {r[0] for r in con.execute("SELECT clave FROM cotizaciones")}
    hashes = {r[0]: r[1] for r in con.execute("SELECT clave, ip_hash FROM cotizaciones")}
    intentos = con.execute("SELECT COUNT(*) FROM intentos").fetchone()[0]
    con.close()
    return claves, hashes, intentos


def test_simular_cuenta_sin_tocar_nada(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    _sembrar(ruta)
    antes = _estado(ruta)

    resumen = retencion.aplicar_retencion(ruta, tmp_path, tmp_path, PLAZO, AHORA, simular=True)

    assert resumen.simulado is True
    assert (resumen.base.borradas, resumen.base.ips_vaciadas, resumen.base.intentos_borrados) == (
        1,
        1,
        1,
    )
    assert resumen.base.sin_fecha == 1
    assert _estado(ruta) == antes


def test_borra_las_vencidas_vacia_la_ip_vencida_y_conserva_el_resto(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    _sembrar(ruta)

    resumen = retencion.aplicar_retencion(ruta, tmp_path, tmp_path, PLAZO, AHORA, simular=False)

    assert (resumen.base.borradas, resumen.base.ips_vaciadas, resumen.base.intentos_borrados) == (
        1,
        1,
        1,
    )
    claves, hashes, intentos = _estado(ruta)
    assert claves == {
        "nueva",
        "ip-vencida",
        "rota",
    }  # la vencida se borró; la de IP vencida y la ilegible siguen
    assert hashes["ip-vencida"] == ""  # hash de IP vencido: columna vaciada
    assert hashes["nueva"] == "hash-vigente"  # IP vigente: no se toca
    assert hashes["rota"] == "hash-rota"  # fecha ilegible: no se toca
    assert intentos == 1  # el intento viejo se borró; el reciente queda


def test_el_plazo_en_meses_decide_que_vence(tmp_path: Path) -> None:
    # Creada en junio de 2027: vence con 12 meses y sigue vigente con 18.
    ruta = _base(tmp_path)
    _sembrar(ruta)
    con = sqlite3.connect(ruta)
    with con:
        _cotizacion(
            con, "media", "2027-06-01T10:00:00+00:00", "hash-media", "2027-09-01T10:00:00+00:00"
        )
    con.close()

    con12 = retencion.aplicar_retencion(ruta, tmp_path, tmp_path, 12, AHORA, simular=True)
    con18 = retencion.aplicar_retencion(ruta, tmp_path, tmp_path, 18, AHORA, simular=True)

    assert con12.base.borradas == 2  # "vieja" y "media"
    assert con18.base.borradas == 1  # solo "vieja"
