# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_primera_marca.py
"""primera_marca_en_ventana: el intento más antiguo de una IP dentro de la ventana, para calcular
Retry-After. Solo cuentan las marcas de esa IP y dentro de la ventana."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)
DESDE = AHORA - timedelta(hours=1)


def test_devuelve_la_marca_mas_antigua_de_esa_ip_dentro_de_la_ventana(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "m.db")
    repo.registrar_intento_y_contar("h", AHORA - timedelta(minutes=50), DESDE)
    repo.registrar_intento_y_contar("h", AHORA - timedelta(minutes=10), DESDE)
    esperada = int((AHORA - timedelta(minutes=50)).timestamp())
    assert repo.primera_marca_en_ventana("h", DESDE) == esperada


def test_ignora_intentos_fuera_de_la_ventana(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "m.db")
    repo.registrar_intento_y_contar("h", AHORA - timedelta(hours=3), AHORA - timedelta(hours=4))
    repo.registrar_intento_y_contar("h", AHORA - timedelta(minutes=20), DESDE)
    esperada = int((AHORA - timedelta(minutes=20)).timestamp())
    assert repo.primera_marca_en_ventana("h", DESDE) == esperada


def test_ignora_intentos_de_otra_ip(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "m.db")
    repo.registrar_intento_y_contar("otra", AHORA - timedelta(minutes=55), DESDE)
    repo.registrar_intento_y_contar("h", AHORA - timedelta(minutes=5), DESDE)
    esperada = int((AHORA - timedelta(minutes=5)).timestamp())
    assert repo.primera_marca_en_ventana("h", DESDE) == esperada


def test_sin_intentos_en_la_ventana_da_none(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "m.db")
    assert repo.primera_marca_en_ventana("h", DESDE) is None
