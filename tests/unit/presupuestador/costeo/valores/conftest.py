# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/conftest.py
"""Mismo contrato para los dos adaptadores: memoria y SQL (sqlite3 como doble)."""

import sqlite3
from pathlib import Path

import pytest
import src.adapters.costeo as adaptadores
from src.domain.costeo.ports import ValoresRepository
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones
from src.infrastructure.mysql.repositories.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)
from src.infrastructure.mysql.repositories.repositorio_valores_sql import RepositorioDeValoresSQL

CARPETA_MIGRACIONES = Path(adaptadores.__file__).parent / "migraciones_sql"


@pytest.fixture(params=["memoria", "sql"])
def repo(request: pytest.FixtureRequest, tmp_path: Path) -> ValoresRepository:
    if request.param == "memoria":
        return RepositorioDeValoresEnMemoria()
    con = sqlite3.connect(tmp_path / "valores.db")
    aplicar_migraciones(con, CARPETA_MIGRACIONES, marcador="?")
    return RepositorioDeValoresSQL(con, marcador="?")
