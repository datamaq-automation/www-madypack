# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/version.py
"""Commit desplegado, para que el chequeo de despliegue confirme la versión que corre."""

from __future__ import annotations

import re
from pathlib import Path

_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
DESCONOCIDA = "desconocida"


def commit_desplegado(commit_env: str, archivo_version: Path) -> str:
    """Prioridad: variable COMMIT, después el archivo VERSION del paquete, y si no, 'desconocida'.
    Solo acepta hexadecimal, así que nunca devuelve texto arbitrario."""
    candidato = commit_env.strip()
    if _COMMIT.match(candidato):
        return candidato
    try:
        leido = archivo_version.read_text(encoding="utf-8").strip()
    except OSError:
        return DESCONOCIDA
    return leido if _COMMIT.match(leido) else DESCONOCIDA
