"""Comando de retención: plazo del entorno, respaldos y exportes. Datos temporales en tmp_path."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cotizaciones.infrastructure import retencion
from cotizaciones.infrastructure.retencion import restar_meses

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)
PLAZO = 24


def test_restar_meses_respeta_el_calendario() -> None:
    assert restar_meses(AHORA, 24) == datetime(2026, 11, 23, 12, 0, tzinfo=UTC)
    assert restar_meses(datetime(2026, 3, 31, tzinfo=UTC), 1) == datetime(2026, 2, 28, tzinfo=UTC)
    assert restar_meses(datetime(2026, 1, 15, tzinfo=UTC), 13) == datetime(2024, 12, 15, tzinfo=UTC)


def test_los_exportes_diarios_no_se_borran() -> None:
    assert not hasattr(retencion, "borrar_exportes")


def test_respaldo_tomado_justo_en_el_corte_se_conserva(tmp_path: Path) -> None:
    corte = restar_meses(AHORA, PLAZO)
    carpeta = tmp_path / "respaldos"
    carpeta.mkdir()
    (carpeta / f"madypack-{corte.strftime('%Y%m%d-%H%M%S')}.db").write_bytes(b"x")
    (carpeta / "madypack-20200101-000000.db").write_bytes(b"x")

    assert retencion.borrar_respaldos(carpeta, corte, simular=False) == 1
    assert (carpeta / f"madypack-{corte.strftime('%Y%m%d-%H%M%S')}.db").exists()


@pytest.mark.parametrize("plazo", [12, 24])
def test_main_usa_el_plazo_del_entorno(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    plazo: int,
) -> None:
    from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite

    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("SECRETO_IP", "x" * 32)
    monkeypatch.setenv("RETENCION_COTIZACIONES_MESES", str(plazo))
    retencion.main(
        ["--simular", "--db", str(ruta), "--respaldos", str(tmp_path), "--ahora", AHORA.isoformat()]
    )
    assert "simulación: no se cambió nada" in capsys.readouterr().out
