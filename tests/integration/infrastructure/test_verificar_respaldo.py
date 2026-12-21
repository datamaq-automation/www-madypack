# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_verificar_respaldo.py
"""Prueba de restauración: respaldos reales hechos con respaldar(), datos en tmp_path."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.infrastructure.cli import verificar_respaldo as vr
from src.infrastructure.cli.respaldar_base import cifrar, respaldar
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def _respaldo(tmp_path: Path, cuantas: int = 2) -> tuple[Path, Path]:
    base = tmp_path / "viva.db"
    repo = RepositorioSQLite(base)
    for i in range(cuantas):
        repo.guardar_si_nueva(_registro(f"fp:{i}"))
    ruta, _ = respaldar(base, tmp_path / "respaldos", datetime(2026, 11, 28, 3, 30, tzinfo=UTC))
    return base, ruta


def test_un_respaldo_sano_se_restaura_y_se_cuenta(tmp_path: Path) -> None:
    base, ruta = _respaldo(tmp_path)
    informe = vr.verificar(ruta, None, base, 26, AHORA)
    assert informe.correcto
    assert (informe.integridad, informe.filas, informe.diferencia_con_base) == ("ok", 2, 0)
    assert informe.edad_horas == pytest.approx(8.5)
    assert informe.columnas_faltantes == ()


def test_informa_las_cotizaciones_nuevas_que_el_respaldo_no_tiene(tmp_path: Path) -> None:
    base, ruta = _respaldo(tmp_path)
    RepositorioSQLite(base).guardar_si_nueva(_registro("fp:nueva"))
    assert vr.verificar(ruta, None, base, None, AHORA).diferencia_con_base == 1


def test_un_respaldo_demasiado_viejo_es_un_problema(tmp_path: Path) -> None:
    _, ruta = _respaldo(tmp_path)
    informe = vr.verificar(ruta, None, None, 6, AHORA)
    assert not informe.correcto


def test_un_respaldo_sin_tablas_es_un_problema(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack-20261128-033000.db"
    sqlite3.connect(ruta).close()
    informe = vr.verificar(ruta, None, None, None, AHORA)
    assert not informe.correcto
    assert any("faltan tablas" in p for p in informe.problemas)


def test_un_archivo_corrupto_no_se_restaura(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack-20261128-033000.db"
    ruta.write_bytes(b"esto no es sqlite" * 100)
    with pytest.raises(vr.ErrorDeRestauracion):
        vr.verificar(ruta, None, None, None, AHORA)


def test_un_respaldo_viejo_sin_columnas_nuevas_se_informa_sin_fallar(tmp_path: Path) -> None:
    _, ruta = _respaldo(tmp_path)
    con = sqlite3.connect(ruta)
    con.execute("ALTER TABLE cotizaciones DROP COLUMN valor_estimado")
    con.commit()
    con.close()
    informe = vr.verificar(ruta, None, None, None, AHORA)
    assert informe.correcto
    assert "valor_estimado" in informe.columnas_faltantes


def test_una_copia_age_necesita_identidad(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack-20261128-033000.db.age"
    ruta.write_bytes(b"x")
    with pytest.raises(vr.ErrorDeRestauracion, match="identidad"):
        vr.verificar(ruta, None, None, None, AHORA)


@pytest.mark.skipif(shutil.which("age") is None, reason="age no está instalado")
def test_ida_y_vuelta_con_age(tmp_path: Path) -> None:
    clave = tmp_path / "clave.txt"
    publica = (
        subprocess.run(["age-keygen", "-o", str(clave)], capture_output=True, text=True, check=True)
        .stderr.split(": ")[-1]
        .strip()
    )
    destinatarios = tmp_path / "publica.txt"
    destinatarios.write_text(publica + "\n")
    base, ruta = _respaldo(tmp_path)
    cifradas = tmp_path / "cifradas"
    cifradas.mkdir()
    copia = cifrar(ruta, destinatarios, cifradas)
    informe = vr.verificar(copia, clave, base, None, AHORA)
    assert informe.correcto
    assert informe.filas == 2


def test_main_imprime_solo_conteos(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _, ruta = _respaldo(tmp_path)
    codigo = vr.main([str(ruta), "--ahora", AHORA.isoformat()])
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "RESTAURACIÓN CORRECTA" in salida
    assert "ejemplo.test" not in salida
    assert "Ana" not in salida


def test_main_falla_si_no_hay_archivo(tmp_path: Path) -> None:
    assert vr.main([str(tmp_path / "no.db")]) == 1
