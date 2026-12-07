# SPDX-License-Identifier: AGPL-3.0-or-later
"""scripts/cuerpo-release.sh: borrador del cuerpo del PR de release, solo lectura de git (#495)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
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
    texto = _correr("HEAD~40", "HEAD").stdout
    assert "Portada en modo directo (MADY_CTA_ASISTIDO=false)" in texto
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
