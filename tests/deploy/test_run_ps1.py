# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_run_ps1.py
"""Sin PowerShell en el CI: se comprueba por texto que run.ps1 usa los mismos módulos que run.sh."""

from __future__ import annotations

import re

from src.infrastructure.settings.config import RAIZ_REPO


def _modulos(archivo: str, patron: str) -> dict[str, str]:
    return dict(re.findall(patron, (RAIZ_REPO / archivo).read_text(encoding="utf-8"), re.M))


def test_los_subcomandos_de_run_ps1_llaman_a_los_modulos_de_run_sh() -> None:
    de_sh = _modulos("run.sh", r"^\s+([\w-]+)\) shift; ejecutar_cli (\S+)")
    de_ps1 = _modulos("run.ps1", r"^\s+'([\w-]+)'\s+\{ '([\w.]+)' \}")
    assert de_ps1 == de_sh
    assert len(de_ps1) == 3
    for modulo in de_ps1.values():
        assert RAIZ_REPO.joinpath(*modulo.split(".")).with_suffix(".py").is_file(), modulo
