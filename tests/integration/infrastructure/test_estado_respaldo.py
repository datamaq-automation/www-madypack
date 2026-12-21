# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_estado_respaldo.py
"""Estado del último respaldo (estado_respaldo): el archivo que lee mady-hub.
Solo archivos temporales. Se prueba el formato exacto, que no lleve nada más que la hora,
el modo y el grupo, y que un fallo deje el archivo anterior intacto."""

from __future__ import annotations

import grp
import json
import os
import re
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
import src.infrastructure.cli.estado_respaldo as estado

MOMENTO = datetime(2026, 11, 9, 6, 30, 12, tzinfo=UTC)
PATRON_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def test_formato_utc_con_z_al_final() -> None:
    assert estado.formatear_utc(MOMENTO) == "2026-11-09T06:30:12Z"


def test_una_hora_con_otra_zona_se_pasa_a_utc() -> None:
    argentina = timezone(timedelta(hours=-3))
    assert estado.formatear_utc(datetime(2026, 11, 9, 3, 30, 12, tzinfo=argentina)) == (
        "2026-11-09T06:30:12Z"
    )


def test_un_momento_sin_zona_se_rechaza() -> None:
    with pytest.raises(ValueError):
        estado.formatear_utc(datetime(2026, 11, 9, 6, 30, 12))


def test_escribe_solo_la_version_y_la_hora_utc(tmp_path: Path) -> None:
    ruta = estado.escribir_estado(tmp_path, MOMENTO, grupo=None)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    assert ruta.name == "ultimo-respaldo.json"
    assert datos == {"respaldo_utc": "2026-11-09T06:30:12Z", "version": 1}
    assert PATRON_UTC.match(datos["respaldo_utc"])


def test_el_archivo_no_lleva_rutas_ni_nombres_de_respaldo(tmp_path: Path) -> None:
    texto = estado.escribir_estado(tmp_path, MOMENTO, grupo=None).read_text(encoding="utf-8")
    for prohibido in ("madypack", ".db", "respaldos", "/var/lib", ".age"):
        assert prohibido not in texto


def test_archivo_con_modo_0640(tmp_path: Path) -> None:
    ruta = estado.escribir_estado(tmp_path, MOMENTO, grupo=None)
    assert ruta.stat().st_mode & 0o777 == 0o640


def test_sin_grupo_el_archivo_queda_con_el_grupo_del_proceso(tmp_path: Path) -> None:
    ruta = estado.escribir_estado(tmp_path, MOMENTO, grupo="")
    assert ruta.stat().st_gid == os.getgid()


def test_con_grupo_el_archivo_lo_lleva(tmp_path: Path) -> None:
    gid_esperado = os.getgid()
    nombre = grp.getgrgid(gid_esperado).gr_name
    ruta = estado.escribir_estado(tmp_path, MOMENTO, grupo=nombre)
    assert ruta.stat().st_gid == gid_esperado


def test_grupo_inexistente_falla_y_no_toca_el_archivo_anterior(tmp_path: Path) -> None:
    anterior = tmp_path / "ultimo-respaldo.json"
    anterior.write_text(
        '{"respaldo_utc": "2026-11-07T06:00:00Z", "version": 1}\n', encoding="utf-8"
    )
    with pytest.raises(ValueError):
        estado.escribir_estado(tmp_path, MOMENTO, grupo="grupo-que-no-existe-xyz")
    assert (
        json.loads(anterior.read_text(encoding="utf-8"))["respaldo_utc"] == "2026-11-07T06:00:00Z"
    )
    assert not list(tmp_path.glob(".ultimo-respaldo.json.*.tmp"))


def test_error_de_escritura_no_deja_temporales_ni_cambia_el_anterior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    anterior = tmp_path / "ultimo-respaldo.json"
    anterior.write_text(
        '{"respaldo_utc": "2026-11-07T06:00:00Z", "version": 1}\n', encoding="utf-8"
    )

    def falla(*args: object, **kwargs: object) -> None:
        raise OSError("disco lleno (simulado)")

    monkeypatch.setattr(estado, "escribir_atomico", falla)
    with pytest.raises(OSError):
        estado.escribir_estado(tmp_path, MOMENTO, grupo=None)
    assert (
        json.loads(anterior.read_text(encoding="utf-8"))["respaldo_utc"] == "2026-11-07T06:00:00Z"
    )


def test_main_sale_con_0_y_escribe_con_el_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(tmp_path))
    monkeypatch.delenv("EXPORT_COTIZACIONES_GRUPO", raising=False)
    assert estado.main([]) == 0
    assert (tmp_path / "ultimo-respaldo.json").is_file()


def test_main_con_grupo_inexistente_sale_con_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(tmp_path))
    monkeypatch.setenv("EXPORT_COTIZACIONES_GRUPO", "grupo-que-no-existe-xyz")
    assert estado.main([]) == 1
    assert not (tmp_path / "ultimo-respaldo.json").exists()
