# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_retencion_vencimientos.py
"""Vencimientos de retención: se fijan al guardar y se completan en bases anteriores."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from src.domain.cotizaciones.entities import Registro
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro


def _vencimientos(ruta: Path, clave: str) -> tuple[str | None, str | None]:
    with sqlite3.connect(ruta) as con:
        fila = con.execute(
            "SELECT retencion_hasta, ip_hash_hasta FROM cotizaciones WHERE clave = ?", (clave,)
        ).fetchone()
    return (fila[0], fila[1])


def test_al_guardar_fija_12_meses_para_datos_y_90_dias_para_la_ip(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    base = _registro("fp:plazos")
    creada = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)
    repo.guardar_si_nueva(replace_creada(base, creada))

    datos, ip = _vencimientos(ruta, "fp:plazos")
    assert datos == "2027-11-23T15:00:00.000000+00:00"
    assert ip == "2027-02-21T15:00:00.000000+00:00"  # creada + 90 días


def test_una_fila_anterior_sin_vencimientos_se_completa_al_abrir(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(
        replace_creada(_registro("fp:vieja"), datetime(2026, 1, 31, 9, 0, tzinfo=UTC))
    )
    with sqlite3.connect(ruta) as con:
        con.execute(
            "UPDATE cotizaciones SET retencion_hasta = NULL, ip_hash_hasta = NULL WHERE clave = ?",
            ("fp:vieja",),
        )

    RepositorioSQLite(ruta)  # reabrir = migrar

    datos, ip = _vencimientos(ruta, "fp:vieja")
    assert datos == "2027-01-31T09:00:00.000000+00:00"
    assert ip == "2026-05-01T09:00:00.000000+00:00"


def test_no_pisa_un_vencimiento_que_ya_existe(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(replace_creada(_registro("fp:fijo"), datetime(2026, 3, 1, tzinfo=UTC)))
    antes = _vencimientos(ruta, "fp:fijo")
    RepositorioSQLite(ruta)
    assert _vencimientos(ruta, "fp:fijo") == antes


def test_una_fecha_ilegible_queda_sin_vencimiento_y_no_rompe_la_apertura(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    repo.guardar_si_nueva(_registro("fp:rota"))
    with sqlite3.connect(ruta) as con:
        con.execute(
            "UPDATE cotizaciones SET creada_en = 'no-es-fecha', retencion_hasta = NULL, "
            "ip_hash_hasta = NULL WHERE clave = ?",
            ("fp:rota",),
        )

    RepositorioSQLite(ruta)

    assert _vencimientos(ruta, "fp:rota") == (None, None)


def replace_creada(registro: Registro, creada: datetime) -> Registro:
    return replace(registro, creada_en=creada, consentimiento_at=creada)
