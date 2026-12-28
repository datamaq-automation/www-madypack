# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_ci_estricto.py
"""Modo estricto del CI local, hook pre-push y argumentos de pre-merge.sh (issue #493). Sin red."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
ESTRICTO = RAIZ / "scripts" / "lib" / "estricto.sh"
PRE_MERGE = RAIZ / "scripts" / "pre-merge.sh"
HOOK = RAIZ / ".githooks" / "pre-push"


def _omitir(estricto: str | None) -> subprocess.CompletedProcess[str]:
    entorno = {"PATH": os.environ["PATH"]}
    if estricto is not None:
        entorno["CI_ESTRICTO"] = estricto
    return subprocess.run(
        ["bash", "-c", f'source "{ESTRICTO}"; omitir_paso eslint "falta Node"'],
        capture_output=True,
        text=True,
        env=entorno,
        check=False,
    )


@pytest.mark.parametrize("valor", [None, "0", ""])
def test_por_defecto_omitir_un_paso_avisa_y_no_falla(valor: str | None) -> None:
    resultado = _omitir(valor)
    assert resultado.returncode == 0
    assert "omitido (eslint)" in resultado.stdout


def test_en_modo_estricto_omitir_un_paso_es_un_error() -> None:
    resultado = _omitir("1")
    assert resultado.returncode == 1
    assert "CI_ESTRICTO=1" in resultado.stderr and "eslint" in resultado.stderr


def test_ci_rechaza_argumentos_desconocidos() -> None:
    resultado = subprocess.run(
        [str(RAIZ / "scripts" / "ci.sh"), "--lento"], capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 2 and "--rapido" in resultado.stderr


def test_el_hook_pre_push_corre_solo_lo_rapido_y_es_ejecutable() -> None:
    assert HOOK.stat().st_mode & stat.S_IXUSR
    assert "ci.sh" in HOOK.read_text() and "--rapido" in HOOK.read_text()


@pytest.mark.parametrize("argumentos", [[], ["abc"], ["12", "13"], ["--no-existe"]])
def test_pre_merge_valida_los_argumentos_sin_tocar_la_red(argumentos: list[str]) -> None:
    resultado = subprocess.run(
        [str(PRE_MERGE), *argumentos], capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 2
    assert resultado.stderr.startswith("pre-merge:")


def test_pre_merge_no_publica_ni_mergea() -> None:
    texto = PRE_MERGE.read_text()
    for prohibido in ("git push", "gh pr merge", "ssh "):
        assert prohibido not in texto
