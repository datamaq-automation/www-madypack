# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_contador_rechazos.py
"""Contador diario de envíos rechazados: sin datos personales, atómico, exportable."""

from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from src.infrastructure.cli.exportar_cotizaciones import exportar, leer_rechazos
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

# 02:30 UTC del 23 es todavía el 22 en Argentina.
NOCHE = datetime(2026, 10, 23, 2, 30, tzinfo=UTC)
MANANA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioSQLite:
    return RepositorioSQLite(tmp_path / "t.db")


def test_suma_por_dia_de_negocio_y_motivo(repo: RepositorioSQLite, tmp_path: Path) -> None:
    repo.contar_rechazo("honeypot", NOCHE)
    repo.contar_rechazo("honeypot", NOCHE)
    repo.contar_rechazo("limite", NOCHE)
    repo.contar_rechazo("honeypot", MANANA)
    assert leer_rechazos(tmp_path / "t.db", date(2026, 10, 22)) == {"honeypot": 2, "limite": 1}
    assert leer_rechazos(tmp_path / "t.db", date(2026, 10, 23)) == {"honeypot": 1}


def test_la_tabla_solo_guarda_dia_motivo_y_cantidad(
    repo: RepositorioSQLite, tmp_path: Path
) -> None:
    repo.contar_rechazo("rapido", NOCHE)
    con = sqlite3.connect(tmp_path / "t.db")
    columnas = [fila[1] for fila in con.execute("PRAGMA table_info(rechazos)")]
    con.close()
    assert columnas == ["dia", "motivo", "cantidad"]


def test_base_anterior_sin_la_tabla_no_falla(tmp_path: Path) -> None:
    ruta = tmp_path / "vieja.db"
    sqlite3.connect(ruta).close()
    assert leer_rechazos(ruta, date(2026, 10, 22)) == {}


def test_el_export_incluye_los_rechazos_del_dia(repo: RepositorioSQLite, tmp_path: Path) -> None:
    repo.contar_rechazo("rapido", NOCHE)
    _, datos = exportar(tmp_path / "t.db", tmp_path / "salida", date(2026, 10, 22))
    assert datos["rechazos_robots"] == {
        "honeypot": 0,
        "rapido": 1,
        "limite": 0,
        "minimo": 0,
        "verificacion": 0,
        "verificacion_no_disponible": 0,
    }
