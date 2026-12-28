# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_valor_estimado_sqlite.py
"""Columna valor_estimado (SPEC 09): nullable, guarda y lee el monto, y migra bases existentes."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro


def _columnas(ruta: Path) -> set[str]:
    with sqlite3.connect(ruta) as con:
        return {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}


def test_guarda_y_lee_el_valor_estimado(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    base = _registro("fp:valor")
    guardado, _ = repo.guardar_si_nueva(replace(base, valor_estimado=Decimal("1250000")))
    leido = repo.obtener(guardado.id or 0)
    assert leido is not None
    assert leido.valor_estimado == Decimal("1250000")


def test_sin_precio_el_valor_queda_none(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    guardado, _ = repo.guardar_si_nueva(_registro("fp:sin"))
    leido = repo.obtener(guardado.id or 0)
    assert leido is not None
    assert leido.valor_estimado is None


def test_la_columna_es_nullable(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    RepositorioSQLite(ruta)
    with sqlite3.connect(ruta) as con:
        not_null = {fila[1]: fila[3] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
    assert not_null["valor_estimado"] == 0


def test_migra_una_base_sin_la_columna(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(_registro("fp:antigua"))
    with sqlite3.connect(ruta) as con:
        con.execute("ALTER TABLE cotizaciones DROP COLUMN valor_estimado")
    assert "valor_estimado" not in _columnas(ruta)

    repo_migrado = RepositorioSQLite(ruta)

    assert "valor_estimado" in _columnas(ruta)
    existente = repo_migrado.obtener_por_clave("fp:antigua")
    assert existente is not None
    assert existente.valor_estimado is None
