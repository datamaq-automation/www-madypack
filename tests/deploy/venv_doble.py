# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/venv_doble.py
"""Doble liviano de venv para pruebas de deploy/instalar.sh sin crear venvs reales en cada test."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def prepopular_venv(raiz: Path, requisitos: bytes = b"") -> None:
    """Crea un venv/bin/python mínimo que delega `-c` a sys.executable y omite `-m pip`."""
    venv = raiz / "venv"
    bin_dir = venv / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    python_doble = bin_dir / "python"
    python_doble.write_text(
        "#!/bin/sh\n"
        'if [ "${1:-}" = "-m" ] && [ "${2:-}" = "pip" ]; then\n'
        "  exit 0\n"
        "fi\n"
        f'exec "{sys.executable}" "$@"\n',
        encoding="utf-8",
    )
    python_doble.chmod(0o755)
    huella = hashlib.sha256(requisitos).hexdigest()
    (venv / ".requisitos.sha256").write_text(huella, encoding="utf-8")
