# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_purga_intentos.py
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)
VENTANA = timedelta(hours=1)


def _marcas(ruta: Path) -> list[tuple[str, int]]:
    con = sqlite3.connect(ruta)
    try:
        return sorted(con.execute("SELECT ip_hash, marca FROM intentos").fetchall())
    finally:
        con.close()


def _sembrar(ruta: Path, filas: list[tuple[str, datetime]]) -> None:
    con = sqlite3.connect(ruta)
    try:
        con.executemany(
            "INSERT INTO intentos (ip_hash, marca) VALUES (?, ?)",
            [(ip, int(marca.timestamp())) for ip, marca in filas],
        )
        con.commit()
    finally:
        con.close()


def test_las_marcas_viejas_se_borran_y_las_de_la_ventana_quedan(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    _sembrar(
        ruta,
        [
            ("otra", AHORA - timedelta(hours=3)),
            ("otra", AHORA - timedelta(minutes=61)),
            ("h", AHORA - timedelta(minutes=59)),
            ("h", AHORA - timedelta(minutes=30)),
        ],
    )
    repo.registrar_intento_y_contar("h", AHORA, AHORA - VENTANA)
    marcas = _marcas(ruta)
    assert all(marca >= int((AHORA - VENTANA).timestamp()) for _, marca in marcas)
    assert [ip for ip, _ in marcas].count("otra") == 0
    assert [ip for ip, _ in marcas].count("h") == 3


def test_el_conteo_de_la_cuota_no_cambia_por_la_purga(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    _sembrar(
        ruta,
        [
            ("h", AHORA - timedelta(hours=2)),
            ("h", AHORA - timedelta(minutes=50)),
            ("h", AHORA - timedelta(minutes=10)),
        ],
    )
    # Dentro de la ventana hay 2 marcas previas; la nueva es la tercera. El viejo no cuenta.
    assert repo.registrar_intento_y_contar("h", AHORA, AHORA - VENTANA) == 3


def test_el_limite_de_marcas_exactamente_en_el_borde_se_conserva(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    _sembrar(ruta, [("h", AHORA - VENTANA)])
    assert repo.registrar_intento_y_contar("h", AHORA, AHORA - VENTANA) == 2
