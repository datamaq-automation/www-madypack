# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_retencion_cli.py
"""CLI de retención en el release: --simular no toca archivos ni filas; la unidad vigente se acepta.

Datos sintéticos en tmp_path. Se ejecuta main() como lo hace la unidad de producción.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.infrastructure.cli import retencion
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)


def _preparar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("SECRETO_IP", "x" * 32)
    monkeypatch.setenv("RETENCION_COTIZACIONES_MESES", "12")
    base = tmp_path / "madypack.db"
    RepositorioSQLite(base)
    columnas = (
        "clave, creada_en, nombre, empresa, email, celular, cantidad, tamano, manija, papel, "
        "logo, comentarios, acepta_promociones, consentimiento_at, consentimiento_version, "
        "estado_mail, estado_confirmacion, ip_hash, ip_hash_hasta"
    )
    fila = (
        "'vieja', '2020-01-01T10:00:00+00:00', 'SIMULADO', 'SIMULADO', 'sim@example.com', '0', "
        "1000, 'M', 'SML', 'K', 'NO', '', 0, '2020-01-01T10:00:00+00:00', 'v1', 'pendiente', "
        "'no_aplica', "
        "'hash-viejo', '2020-04-01T10:00:00+00:00'"
    )
    con = sqlite3.connect(base)
    with con:
        con.execute(f"INSERT INTO cotizaciones ({columnas}) VALUES ({fila})")
    con.close()
    exportes = tmp_path / "exportes"
    exportes.mkdir()
    (exportes / "2020-01-01.json").write_text("[]")
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    (respaldos / "madypack-20200101-000000.db").write_bytes(b"x")
    return base, exportes, respaldos


def _filas(base: Path) -> int:
    con = sqlite3.connect(base)
    try:
        cantidad: int = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
        return cantidad
    finally:
        con.close()


def _argumentos(base: Path, exportes: Path, respaldos: Path, *extra: str) -> list[str]:
    return [
        "--db",
        str(base),
        "--exportes",
        str(exportes),
        "--respaldos",
        str(respaldos),
        "--ahora",
        AHORA.isoformat(),
        *extra,
    ]


def test_simular_no_borra_archivos_ni_filas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base, exportes, respaldos = _preparar(tmp_path, monkeypatch)
    assert retencion.main(_argumentos(base, exportes, respaldos, "--simular")) == 0
    assert _filas(base) == 1
    assert (exportes / "2020-01-01.json").exists()
    assert (respaldos / "madypack-20200101-000000.db").exists()
    assert "simulación: no se borró nada" in capsys.readouterr().out


def test_sin_simular_el_mismo_comando_si_borra_y_sirve_de_control(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, exportes, respaldos = _preparar(tmp_path, monkeypatch)
    assert retencion.main(_argumentos(base, exportes, respaldos)) == 0
    assert _filas(base) == 0
    # Los exportes no se borran nunca: son solo conteos y su plazo es «sin plazo» (07/12/2026).
    assert (exportes / "2020-01-01.json").exists()
    assert not (respaldos / "madypack-20200101-000000.db").exists()


def test_la_unidad_de_produccion_se_acepta_con_sus_opciones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # La unidad vigente llama con --simular --exportes CARPETA --respaldos CARPETA: no debe fallar.
    base, exportes, respaldos = _preparar(tmp_path, monkeypatch)
    assert retencion.main(_argumentos(base, exportes, respaldos, "--simular")) == 0
