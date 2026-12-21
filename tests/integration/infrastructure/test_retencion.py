# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_retencion.py
"""Comando de retención: plazo del entorno, exportes y respaldos. Datos temporales en tmp_path."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.infrastructure.cli import retencion
from src.infrastructure.cli.retencion import restar_meses

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)
PLAZO = 12


def test_restar_meses_respeta_el_calendario() -> None:
    assert restar_meses(AHORA, 12) == datetime(2027, 11, 23, 12, 0, tzinfo=UTC)
    assert restar_meses(datetime(2026, 3, 31, tzinfo=UTC), 1) == datetime(2026, 2, 28, tzinfo=UTC)
    assert restar_meses(datetime(2026, 1, 15, tzinfo=UTC), 13) == datetime(2024, 12, 15, tzinfo=UTC)


def test_los_exportes_no_se_borran_nunca_por_retencion(tmp_path: Path) -> None:
    import sqlite3

    base = tmp_path / "base.db"
    con = sqlite3.connect(base)
    con.executescript(
        "CREATE TABLE cotizaciones (id INTEGER PRIMARY KEY, creada_en TEXT, retencion_hasta TEXT,"
        " ip_hash_hasta TEXT, ip_hash TEXT);"
        "CREATE TABLE intentos (marca INTEGER);"
    )
    con.commit()
    con.close()
    carpeta = tmp_path / "exportes"
    carpeta.mkdir()
    for nombre in ("2020-01-01", "2027-11-22", "2028-01-01"):
        (carpeta / f"{nombre}.json").write_text("[]")

    resumen = retencion.aplicar_retencion(
        base, carpeta, tmp_path / "respaldos", PLAZO, AHORA, simular=False
    )

    assert resumen.exportes == 0
    assert sorted(p.stem for p in carpeta.glob("*.json")) == [
        "2020-01-01",
        "2027-11-22",
        "2028-01-01",
    ]


def test_respaldo_tomado_justo_en_el_corte_se_conserva(tmp_path: Path) -> None:
    corte = restar_meses(AHORA, PLAZO)
    carpeta = tmp_path / "respaldos"
    carpeta.mkdir()
    (carpeta / f"madypack-{corte.strftime('%Y%m%d-%H%M%S')}.db").write_bytes(b"x")
    (carpeta / "madypack-20200101-000000.db").write_bytes(b"x")

    assert retencion.borrar_respaldos(carpeta, corte, simular=False) == 1
    assert (carpeta / f"madypack-{corte.strftime('%Y%m%d-%H%M%S')}.db").exists()


@pytest.mark.parametrize("plazo", [12, 18])
def test_main_usa_el_plazo_del_entorno(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    plazo: int,
) -> None:
    from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("SECRETO_IP", "x" * 32)
    monkeypatch.setenv("RETENCION_COTIZACIONES_MESES", str(plazo))
    retencion.main(
        [
            "--simular",
            "--db",
            str(ruta),
            "--exportes",
            str(tmp_path),
            "--respaldos",
            str(tmp_path),
            "--ahora",
            AHORA.isoformat(),
        ]
    )
    assert "simulación: no se borró nada" in capsys.readouterr().out
