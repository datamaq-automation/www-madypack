# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mismo contrato para los dos adaptadores: memoria y SQL (sqlite3 como doble)."""

import sqlite3
from pathlib import Path

import pytest

import presupuestador.costeo.adapters as adaptadores
from domain.costeo.valores.vigencia import RepositorioDeValores
from presupuestador.costeo.adapters.migraciones import aplicar_migraciones
from presupuestador.costeo.adapters.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)
from presupuestador.costeo.adapters.repositorio_valores_sql import RepositorioDeValoresSQL

CARPETA_MIGRACIONES = Path(adaptadores.__file__).parent / "migraciones_sql"


@pytest.fixture(params=["memoria", "sql"])
def repo(request: pytest.FixtureRequest, tmp_path: Path) -> RepositorioDeValores:
    if request.param == "memoria":
        return RepositorioDeValoresEnMemoria()
    con = sqlite3.connect(tmp_path / "valores.db")
    aplicar_migraciones(con, CARPETA_MIGRACIONES, marcador="?")
    return RepositorioDeValoresSQL(con, marcador="?")
