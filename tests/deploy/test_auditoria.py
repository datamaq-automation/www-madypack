# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_auditoria.py
"""scripts/auditoria.sh: informativa, opt-in, sin tocar ci.sh (#494). Herramientas simuladas."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "auditoria.sh"


def _doble(carpeta: Path, nombre: str, codigo: int) -> None:
    ruta = carpeta / nombre
    ruta.write_text(f'#!/bin/bash\necho "{nombre} $*" >> "{carpeta}/llamadas"\nexit {codigo}\n')
    ruta.chmod(0o755)


def _correr(
    carpeta: Path, *args: str, pip: int | None = None, leaks: int | None = None
) -> subprocess.CompletedProcess[str]:
    for nombre, codigo in (("pip-audit", pip), ("gitleaks", leaks)):
        if codigo is not None:
            _doble(carpeta, nombre, codigo)
    # PATH mínimo: solo los dobles y lo básico, para que no aparezcan las herramientas reales.
    entorno = {"PATH": f"{carpeta}:/usr/bin:/bin"}
    return subprocess.run(
        [str(SCRIPT), *args], capture_output=True, text=True, env=entorno, check=False
    )


def test_sin_herramientas_informa_y_sale_con_0(tmp_path: Path) -> None:
    resultado = _correr(tmp_path)
    assert resultado.returncode == 0
    assert resultado.stdout.count("no se corrió (no está instalado)") == 2


def test_sin_herramientas_el_modo_estricto_falla(tmp_path: Path) -> None:
    assert _correr(tmp_path, "--estricto").returncode == 1


def test_todo_limpio_sale_con_0_incluso_estricto(tmp_path: Path) -> None:
    resultado = _correr(tmp_path, "--estricto", pip=0, leaks=0)
    assert resultado.returncode == 0
    assert "sin vulnerabilidades" in resultado.stdout and "sin secretos" in resultado.stdout
    llamadas = (tmp_path / "llamadas").read_text()
    assert "requirements/requirements.txt --no-deps --disable-pip" in llamadas
    assert "--redact" in llamadas  # nunca imprime el valor de un secreto


@pytest.mark.parametrize(("pip", "leaks"), [(1, 0), (0, 1)])
def test_un_hallazgo_es_informativo_salvo_en_modo_estricto(
    tmp_path: Path, pip: int, leaks: int
) -> None:
    assert _correr(tmp_path, pip=pip, leaks=leaks).returncode == 0
    assert "HALLAZGOS" in _correr(tmp_path).stdout
    assert _correr(tmp_path, "--estricto").returncode == 1


def test_argumentos_invalidos_salen_con_2(tmp_path: Path) -> None:
    assert _correr(tmp_path, "--otra").returncode == 2
    assert _correr(tmp_path, "--estricto", "x").returncode == 2


def test_no_forma_parte_de_ci_ni_del_pre_merge() -> None:
    # ci.sh solo la lista para shellcheck (revisión de estilo); no la ejecuta.
    ci = (RAIZ / "scripts" / "ci.sh").read_text().splitlines()
    ejecuta = [
        linea
        for linea in ci
        if "auditoria" in linea and not linea.lstrip().startswith("shellcheck")
    ]
    assert ejecuta == []
    assert "auditoria" not in (RAIZ / "scripts" / "pre-merge.sh").read_text()
