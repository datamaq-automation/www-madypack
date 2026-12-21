# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_verificar_instalador.py
"""scripts/verificar-instalador.sh: el instalador del servidor debe ser el de deploy/ del commit.

Cada prueba arma un repo git temporal con deploy/instalar.sh y una copia del verificador: no toca
rutas reales del servidor."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
VERIFICADOR = RAIZ / "scripts" / "verificar-instalador.sh"


def _git(repo: Path, *args: str) -> str:
    resultado = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=prueba",
            "-c",
            "user.email=prueba@ejemplo.test",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return resultado.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    raiz = tmp_path / "repo"
    (raiz / "scripts").mkdir(parents=True)
    (raiz / "deploy").mkdir()
    shutil.copy(VERIFICADOR, raiz / "scripts" / "verificar-instalador.sh")
    (raiz / "deploy" / "instalar.sh").write_text(
        "#!/bin/bash\necho version uno\n", encoding="utf-8"
    )
    _git(raiz, "init", "-q")
    _git(raiz, "add", ".")
    _git(raiz, "commit", "-q", "-m", "primer commit de prueba")
    commit = _git(raiz, "rev-parse", "HEAD")
    return raiz, commit


def _correr(raiz: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(raiz / "scripts" / "verificar-instalador.sh"), *args],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def test_coincidencia_pasa(repo: tuple[Path, str], tmp_path: Path) -> None:
    raiz, commit = repo
    instalado = tmp_path / "madypack-install"
    shutil.copy(raiz / "deploy" / "instalar.sh", instalado)
    resultado = _correr(raiz, "--commit", commit, "--archivo", str(instalado))
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "OK" in resultado.stdout


def test_no_coincidencia_falla_y_pide_actualizar(repo: tuple[Path, str], tmp_path: Path) -> None:
    raiz, commit = repo
    instalado = tmp_path / "madypack-install"
    instalado.write_text("#!/bin/bash\necho version vieja\n", encoding="utf-8")
    resultado = _correr(raiz, "--commit", commit, "--archivo", str(instalado))
    assert resultado.returncode == 1
    assert "NO coincide" in resultado.stderr
    assert "Actualizar el instalador" in resultado.stderr
    assert _sha(instalado) in resultado.stderr


def test_instalador_ausente_falla_con_mensaje(repo: tuple[Path, str], tmp_path: Path) -> None:
    raiz, commit = repo
    ausente = tmp_path / "no-existe" / "madypack-install"
    resultado = _correr(raiz, "--commit", commit, "--archivo", str(ausente))
    assert resultado.returncode == 1
    assert "no existe el instalador instalado" in resultado.stderr
    assert "Copiar deploy/instalar.sh" in resultado.stderr


def test_enlace_simbolico_no_se_acepta(repo: tuple[Path, str], tmp_path: Path) -> None:
    raiz, commit = repo
    destino = tmp_path / "real"
    shutil.copy(raiz / "deploy" / "instalar.sh", destino)
    enlace = tmp_path / "madypack-install"
    enlace.symlink_to(destino)
    resultado = _correr(raiz, "--commit", commit, "--archivo", str(enlace))
    assert resultado.returncode == 1
    assert "no existe el instalador instalado" in resultado.stderr


def test_sha256_informado_por_devops(repo: tuple[Path, str]) -> None:
    raiz, commit = repo
    correcto = hashlib.sha256((raiz / "deploy" / "instalar.sh").read_bytes()).hexdigest()
    assert _correr(raiz, "--commit", commit, "--sha256", correcto).returncode == 0
    otro = "0" * 64
    resultado = _correr(raiz, "--commit", commit, "--sha256", otro)
    assert resultado.returncode == 1
    assert "NO coincide" in resultado.stderr


@pytest.mark.parametrize(
    "argumentos",
    [
        [],
        ["--commit", "abc"],
        ["--commit", "a" * 40],
        ["--commit", "a" * 40, "--sha256", "XYZ"],
        ["--commit", "a" * 40, "--sha256", "0" * 64, "--archivo", "/nada"],
        ["--commit", "a" * 40, "--otra-cosa"],
    ],
)
def test_argumentos_invalidos_salen_con_2(repo: tuple[Path, str], argumentos: list[str]) -> None:
    raiz, _ = repo
    resultado = _correr(raiz, *argumentos)
    assert resultado.returncode == 2, resultado.stderr
