# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_cuerpo_release.py
"""scripts/cuerpo-release.sh: borrador del cuerpo del PR de release, solo lectura de git (#495)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "cuerpo-release.sh"


def _correr(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, check=False)


def test_el_borrador_tiene_las_siete_secciones_y_las_marcas_a_completar() -> None:
    resultado = _correr("HEAD~3", "HEAD")
    assert resultado.returncode == 0, resultado.stderr
    for seccion in ("### 1.", "### 2.", "### 3.", "### 4.", "### 5.", "### 6.", "### 7."):
        assert seccion in resultado.stdout
    assert resultado.stdout.count("⟦A COMPLETAR") >= 7
    assert "### No verificado" in resultado.stdout


def test_lista_los_pr_agrupados_por_tema_y_calcula_la_portada() -> None:
    # Desde antes del último PR mergeado: un número fijo de commits falla en ramas largas.
    ultimo_merge = subprocess.run(
        [
            "git",
            "log",
            "--first-parent",
            "--merges",
            "--grep=^Merge pull request #",
            "-1",
            "--format=%H",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=RAIZ,
    ).stdout.strip()
    assert ultimo_merge, "no hay ningún PR mergeado en el historial"
    texto = _correr(f"{ultimo_merge}^1", "HEAD").stdout
    assert "Portada en modo directo (ES_WHATSAPP=true)" in texto
    assert "- #" in texto and "**" in texto


@pytest.mark.parametrize(
    "argumentos", [["no-existe-xyz"], ["HEAD", "no-existe-xyz"], ["a", "b", "c"]]
)
def test_argumentos_invalidos_salen_con_2(argumentos: list[str]) -> None:
    resultado = _correr(*argumentos)
    assert resultado.returncode == 2 and resultado.stderr.startswith("cuerpo-release:")


def test_el_script_solo_lee_git() -> None:
    texto = SCRIPT.read_text()
    for prohibido in ("git push", "gh pr", "ssh ", "git commit", "git merge", "pytest"):
        assert prohibido not in texto
