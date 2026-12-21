# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_estricto.py
"""CI_ESTRICTO convierte un skip por herramienta ausente en fallo (tests/estricto.py)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.estricto import es_skip_por_herramienta

BACKEND = Path(__file__).resolve().parents[2]

PRUEBAS = """
import pytest

@pytest.mark.skip(reason="node no está instalado")
def test_sin_herramienta(): ...

@pytest.mark.skip(reason="faltan variables MADY_MYSQL_* (integración omitida)")
def test_otro_motivo(): ...
"""


@pytest.mark.parametrize(
    "motivo",
    [
        "node no está instalado",
        "age no está instalado en esta máquina",
        "no hay Apache con módulos",
        "falta Node o npm ci",
        "eslint no está instalado (npm ci)",
    ],
)
def test_motivos_de_herramienta_ausente(motivo: str) -> None:
    assert es_skip_por_herramienta(motivo)


@pytest.mark.parametrize(
    "motivo", ["permisos POSIX", "faltan variables MADY_MYSQL_*", "solo en la corrida aislada"]
)
def test_otros_motivos_no_cuentan(motivo: str) -> None:
    assert not es_skip_por_herramienta(motivo)


def _correr(tmp_path: Path, estricto: str) -> subprocess.CompletedProcess[str]:
    (tmp_path / "test_ejemplo.py").write_text(PRUEBAS, encoding="utf-8")
    entorno = {**os.environ, "MADY_CI_ESTRICTO": estricto, "PYTHONPATH": str(BACKEND)}
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "tests.unit.estricto",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(tmp_path),
            "-c",
            "/dev/null",
            str(tmp_path / "test_ejemplo.py"),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=entorno,
        check=False,
    )


def test_en_modo_estricto_solo_el_skip_por_herramienta_falla(tmp_path: Path) -> None:
    resultado = _correr(tmp_path, "1")
    assert resultado.returncode == 1
    assert "1 skipped, 1 error" in resultado.stdout
    assert "CI_ESTRICTO" in resultado.stdout


def test_sin_modo_estricto_los_skips_siguen_siendo_skips(tmp_path: Path) -> None:
    resultado = _correr(tmp_path, "0")
    assert resultado.returncode == 0 and "2 skipped" in resultado.stdout
