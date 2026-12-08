# SPDX-License-Identifier: AGPL-3.0-or-later
"""run.sh crea backend/.env con permisos 0600, aunque el umask sea el habitual (022)."""

from __future__ import annotations

import re
import stat
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]


def _funcion_preparar_env() -> str:
    texto = (RAIZ / "run.sh").read_text(encoding="utf-8")
    coincidencia = re.search(r"^preparar_env\(\) \{\n.*?^\}\n", texto, re.MULTILINE | re.DOTALL)
    assert coincidencia, "run.sh ya no define preparar_env"
    return coincidencia.group(0)


def _ejecutar(raiz: Path) -> None:
    guion = f"umask 022\nRAIZ={raiz}\n{_funcion_preparar_env()}preparar_env\n"
    subprocess.run(["bash", "-c", guion], check=True, capture_output=True)


def test_env_nuevo_queda_0600_con_umask_022(tmp_path: Path) -> None:
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / ".env.example").write_text("SECRETO_IP=\n", encoding="utf-8")
    (tmp_path / "backend" / ".env.example").chmod(0o644)
    _ejecutar(tmp_path)
    env = tmp_path / "backend" / ".env"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert env.read_text(encoding="utf-8") == "SECRETO_IP=\n"


def test_un_env_existente_no_se_pisa(tmp_path: Path) -> None:
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / ".env.example").write_text("A=1\n", encoding="utf-8")
    env = tmp_path / "backend" / ".env"
    env.write_text("A=2\n", encoding="utf-8")
    _ejecutar(tmp_path)
    assert env.read_text(encoding="utf-8") == "A=2\n"
