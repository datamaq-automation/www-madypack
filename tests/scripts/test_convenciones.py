# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/scripts/test_convenciones.py
"""Convenciones de scripts shell (`scripts/`, `deploy/`, `run.sh`, `.githooks/`)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
NOMBRE_VALIDO = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.sh$")
EXCEPCIONES_PYTHON_INLINE = frozenset({"scripts/publicacion/respaldo.sh"})


def _scripts_versionados() -> list[Path]:
    salida = subprocess.check_output(
        ["git", "ls-files", "*.sh", ".githooks/*"],
        cwd=RAIZ,
        text=True,
    )
    return [RAIZ / rel for rel in salida.splitlines() if rel]


def test_convenciones_scripts_shell() -> None:
    for script in _scripts_versionados():
        rel = script.relative_to(RAIZ).as_posix()
        texto = script.read_text(encoding="utf-8")
        lineas = texto.splitlines()
        efectivas = [
            linea for linea in lineas if linea.strip() and not linea.lstrip().startswith("#")
        ]
        assert len(efectivas) <= 400, f"{rel} supera 400 líneas efectivas ({len(efectivas)})"
        if rel not in EXCEPCIONES_PYTHON_INLINE:
            assert "python -c" not in texto and "python3 -c" not in texto, f"python -c en {rel}"
            assert not re.search(r"python3?\s+<<", texto), f"heredoc de Python en {rel}"

        if rel.startswith("scripts/lib/"):
            assert lineas[0].startswith("# shellcheck shell=bash"), rel
            assert not re.search(r"^\s*set\s+-", texto, re.MULTILINE), f"set en lib {rel}"
            assert not re.search(r"^\s*exit\b", texto, re.MULTILINE), f"exit en lib {rel}"
        elif rel.endswith(".sh"):
            assert NOMBRE_VALIDO.match(script.name), rel
            assert lineas[0] == "#!/usr/bin/env bash", rel
            assert "set -euo pipefail" in texto, f"falta set -euo pipefail en {rel}"
