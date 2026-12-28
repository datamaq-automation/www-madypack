# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_estado_comercial.py
"""Seguimiento comercial por línea de comandos, datos en tmp_path."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.infrastructure.cli import estado_comercial as ec
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def _base(tmp_path: Path, cuantas: int = 2) -> Path:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta)
    for i in range(cuantas):
        repo.guardar_si_nueva(_registro(f"fp:{i}"))
    return ruta


def _fila(ruta: Path, id_: int) -> tuple[str, str | None]:
    con = sqlite3.connect(ruta)
    try:
        estado, primera = con.execute(
            "SELECT estado_comercial, primera_respuesta_en FROM cotizaciones WHERE id = ?", (id_,)
        ).fetchone()
        return str(estado), primera
    finally:
        con.close()


def test_salir_de_nueva_fija_la_primera_respuesta(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    assert ec.marcar(ruta, 1, "contactada", AHORA, simular=False) == ("nueva", "contactada")
    assert _fila(ruta, 1) == ("contactada", AHORA.isoformat())
    assert _fila(ruta, 2) == ("nueva", None)  # las demás no se tocan


def test_la_primera_respuesta_no_se_pisa_en_los_cambios_siguientes(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    ec.marcar(ruta, 1, "contactada", AHORA, simular=False)
    ec.marcar(ruta, 1, "cotizada", AHORA + timedelta(days=2), simular=False)
    assert _fila(ruta, 1) == ("cotizada", AHORA.isoformat())


def test_volver_a_nueva_conserva_la_primera_respuesta(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    ec.marcar(ruta, 1, "contactada", AHORA, simular=False)
    ec.marcar(ruta, 1, "nueva", AHORA + timedelta(hours=1), simular=False)
    assert _fila(ruta, 1) == ("nueva", AHORA.isoformat())


def test_simular_no_escribe(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    assert ec.marcar(ruta, 1, "ganada", AHORA, simular=True) == ("nueva", "ganada")
    assert _fila(ruta, 1) == ("nueva", None)


def test_mismo_estado_o_id_inexistente_se_rechazan(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    with pytest.raises(ec.ErrorDeEstado, match="ya está"):
        ec.marcar(ruta, 1, "nueva", AHORA, simular=False)
    with pytest.raises(ec.ErrorDeEstado, match="no existe"):
        ec.marcar(ruta, 99, "contactada", AHORA, simular=False)


def test_contar_por_estado_trae_los_cinco(tmp_path: Path) -> None:
    ruta = _base(tmp_path, 3)
    ec.marcar(ruta, 1, "perdida", AHORA, simular=False)
    assert ec.contar_por_estado(ruta) == {
        "nueva": 2,
        "contactada": 0,
        "cotizada": 0,
        "ganada": 0,
        "perdida": 1,
    }


def test_buscar_por_email_da_id_fecha_y_estado_sin_otros_datos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _base(tmp_path, 1)
    assert ec.main(["--db", str(ruta), "listar", "--email", " ANA@ejemplo.test "]) == 0
    salida = capsys.readouterr().out
    assert salida.startswith("id 1 · ")
    assert salida.strip().endswith("· nueva")
    assert "Ana" not in salida
    assert "ejemplo.test" not in salida


def test_main_marcar_y_errores(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ruta = _base(tmp_path)
    args = ["--db", str(ruta), "marcar", "--id", "1", "--estado", "contactada"]
    assert ec.main(args) == 0
    assert "de «nueva» a «contactada»" in capsys.readouterr().out
    assert ec.main(args) == 1  # ya estaba contactada
    assert "no se cambió" in capsys.readouterr().out
    assert ec.main(["--db", str(tmp_path / "no.db"), "listar"]) == 1
