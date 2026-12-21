# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_release_preparar.py
"""scripts/release.sh preparar: paquete e INFORME.md, sin conectarse a ningún servidor (#494)."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
RELEASE = RAIZ / "scripts" / "release.sh"


def _preparar(salida: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(RELEASE), "preparar", "HEAD", "--salida", str(salida), *args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("argumentos", [[], ["desplegar"], ["--no-existe"]])
def test_argumentos_invalidos_salen_con_2_sin_tocar_nada(argumentos: list[str]) -> None:
    resultado = subprocess.run(
        [str(RELEASE), *argumentos], capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 2 and resultado.stderr.startswith("release:")


def test_un_commit_inexistente_se_rechaza(tmp_path: Path) -> None:
    resultado = subprocess.run(
        [str(RELEASE), "preparar", "no-existe-xyz", "--salida", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 2 and "no es un commit" in resultado.stderr


def test_arma_el_paquete_y_el_informe_con_los_hashes_correctos(tmp_path: Path) -> None:
    resultado = _preparar(tmp_path)
    assert resultado.returncode == 0, resultado.stderr
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.strip()
    paquete = tmp_path / f"madypack-backend-{sha}.tar.gz"
    assert paquete.is_file() and (tmp_path / f"{paquete.name}.sha256").is_file()
    informe = (tmp_path / "INFORME.md").read_text()
    assert hashlib.sha256(paquete.read_bytes()).hexdigest() in informe
    instalador = subprocess.run(
        ["git", "show", f"{sha}:deploy/instalar.sh"], cwd=RAIZ, capture_output=True, check=True
    ).stdout
    assert hashlib.sha256(instalador).hexdigest() in informe
    assert "No se conectó a ningún servidor" in informe and "Qué NO verifica" in informe


def test_el_hash_de_la_portada_original_es_de_64_hex(tmp_path: Path) -> None:
    assert _preparar(tmp_path).returncode == 0
    linea = next(
        x
        for x in (tmp_path / "INFORME.md").read_text().splitlines()
        if "**Portada en modo directo" in x
    )
    assert len(linea.split("`")[1]) == 64


def test_el_script_no_se_conecta_ni_publica() -> None:
    texto = RELEASE.read_text()
    for prohibido in ("ssh ", "scp ", "git push", "gh pr", "desplegar-staging", "--llave"):
        assert prohibido not in texto
