# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_importador_produccion_sql.py
"""Importador de tiradas a SQLite: idempotente y sin sobrescribir. Datos sintéticos."""

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from src.adapters.costeo.gateways.importador_produccion_sql import (
    ConflictoDeImportacion,
    importar,
)
from src.domain.costeo.value_objects import RegistroTirada
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones

CARPETA = Path(__file__).resolve().parents[5] / "src" / "adapters" / "costeo" / "migraciones_sql"


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    aplicar_migraciones(con, CARPETA, marcador="?")
    con.commit()
    return con


def _reg(periodo: str, buena: int) -> RegistroTirada:
    return RegistroTirada(
        periodo,
        date(2026, 1, 15),
        "12,5 x 8 x 19",
        "Kraft marrón",
        buena,
        2,
        Decimal("10.5"),
        Decimal("9.8"),
        Decimal("0.7"),
    )


def test_una_carga_escribe_produccion_tiradas_y_el_historial() -> None:
    con = _con()
    estado = importar(
        con,
        [_reg("2026-01", 1000), _reg("2026-01", 500)],
        huella="a" * 64,
        fuente="planilla",
        conteos="leidas=2",
        marcador="?",
    )
    assert estado == "importado"
    assert con.execute("SELECT bolsas_buenas FROM produccion_mensual").fetchall() == [(1500,)]
    assert con.execute("SELECT COUNT(*) FROM tirada").fetchone() == (2,)
    assert con.execute("SELECT COUNT(*) FROM importacion").fetchone() == (1,)


def test_el_mismo_archivo_no_duplica_nada() -> None:
    con = _con()
    importar(
        con, [_reg("2026-01", 1000)], huella="b" * 64, fuente="planilla", conteos="x", marcador="?"
    )
    estado = importar(
        con, [_reg("2026-01", 1000)], huella="b" * 64, fuente="planilla", conteos="x", marcador="?"
    )
    assert estado == "ya_importado"
    assert con.execute("SELECT COUNT(*) FROM tirada").fetchone() == (1,)


def test_un_periodo_de_otra_carga_no_se_sobrescribe() -> None:
    con = _con()
    importar(
        con, [_reg("2026-01", 1000)], huella="c" * 64, fuente="planilla", conteos="x", marcador="?"
    )
    with pytest.raises(ConflictoDeImportacion):
        importar(
            con,
            [_reg("2026-01", 900)],
            huella="d" * 64,
            fuente="planilla",
            conteos="x",
            marcador="?",
        )
    assert con.execute("SELECT bolsas_buenas FROM produccion_mensual").fetchall() == [(1000,)]
