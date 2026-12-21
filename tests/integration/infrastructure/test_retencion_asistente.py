# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_retencion_asistente.py
"""Retención de las tablas del asistente en el job diario (SPEC 20 y SPEC 14: 12 meses).

Datos sintéticos en una base temporal.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.domain.asistente.entities import Conversacion
from src.domain.cotizaciones.services import sumar_meses
from src.infrastructure.cli import purga, retencion
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)
VIEJA = AHORA - timedelta(days=400)
RECIENTE = AHORA - timedelta(days=30)


def _base(tmp_path: Path) -> Path:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    repo = RepositorioConversacionesSQLite(ruta, lambda m: sumar_meses(m, 12))
    repo.guardar("vieja", Conversacion(), VIEJA)
    repo.guardar("reciente", Conversacion(), RECIENTE)
    repo.registrar_no_entendido("viejo <telefono>", VIEJA)
    repo.registrar_no_entendido("reciente", RECIENTE)
    return ruta


def _contenido(ruta: Path) -> tuple[list[str], list[str]]:
    with sqlite3.connect(ruta) as con:
        ids = [f[0] for f in con.execute("SELECT id FROM asistente_conversaciones ORDER BY id")]
        textos = [f[0] for f in con.execute("SELECT texto FROM asistente_no_entendidos")]
    return ids, textos


def _aplicar(tmp_path: Path, ruta: Path, simular: bool) -> retencion.Resumen:
    return retencion.aplicar_retencion(
        ruta, tmp_path / "exportes", tmp_path / "respaldos", 12, AHORA, simular
    )


def test_el_job_diario_borra_lo_vencido_del_asistente(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    resumen = _aplicar(tmp_path, ruta, simular=False)
    assert resumen.base.asistente_borradas == 2
    assert _contenido(ruta) == (["reciente"], ["reciente"])


def test_simular_cuenta_sin_borrar(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    assert _aplicar(tmp_path, ruta, simular=True).base.asistente_borradas == 2
    assert _contenido(ruta) == (["reciente", "vieja"], ["viejo <telefono>", "reciente"])


def test_una_fecha_ilegible_no_se_toca(tmp_path: Path) -> None:
    ruta = _base(tmp_path)
    with sqlite3.connect(ruta) as con:
        con.execute("UPDATE asistente_conversaciones SET retencion_hasta = 'x' WHERE id = 'vieja'")
    assert _aplicar(tmp_path, ruta, simular=False).base.asistente_borradas == 1
    assert _contenido(ruta)[0] == ["reciente", "vieja"]


def test_una_base_sin_las_tablas_del_asistente_no_falla(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    assert purga.purgar_base(ruta, AHORA, 12, simular=False).asistente_borradas == 0


class _Ajustes:
    retencion_cotizaciones_meses = 12

    def __init__(self, ruta: Path) -> None:
        self.ruta_base_datos = ruta


def test_la_salida_del_comando_informa_el_conteo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    ruta = _base(tmp_path)
    monkeypatch.setattr(retencion, "cargar_ajustes", lambda: _Ajustes(ruta))
    argumentos = ["--simular", "--ahora", AHORA.isoformat()]
    argumentos += ["--exportes", str(tmp_path / "e"), "--respaldos", str(tmp_path / "r")]
    assert retencion.main(argumentos) == 0
    assert "filas del asistente se borrarían: 2" in capsys.readouterr().out
