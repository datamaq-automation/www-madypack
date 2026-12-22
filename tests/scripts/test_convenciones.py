# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/scripts/test_convenciones.py
"""Convenciones de scripts shell (`scripts/`, `deploy/`, `run.sh`, `.githooks/`)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from tests.test_architecture import (
    _expired_exception_errors,
    _load_exceptions,
    _match_exception,
    find_project_root,
)

NOMBRE_VALIDO = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.sh$")
UBICACIONES_PROHIBIDAS = ("tmp/", "data/", "tests/")
MAX_LINEAS_EFECTIVAS = 400


def _scripts_en_repo(root: Path) -> list[Path]:
    """Lista scripts .sh y .githooks/* (usa git ls-files si hay .git)."""
    if (root / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(root), "ls-files", "*.sh", ".githooks/*"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            prefix = ""
            top = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                check=False,
            )
            if top.returncode == 0:
                top_path = Path(top.stdout.strip()).resolve()
                if root.resolve() != top_path:
                    prefix = root.resolve().relative_to(top_path).as_posix() + "/"
            paths: list[Path] = []
            for rel in res.stdout.splitlines():
                if not rel or (prefix and not rel.startswith(prefix)):
                    continue
                local_rel = rel[len(prefix) :]
                candidate = root / local_rel
                if candidate.is_file():
                    paths.append(candidate)
            return sorted(paths)

    found: list[Path] = []
    for item in root.rglob("*.sh"):
        if not any(
            part in (".git", ".venv", "node_modules") for part in item.relative_to(root).parts
        ):
            found.append(item)
    hooks_dir = root / ".githooks"
    if hooks_dir.is_dir():
        for item in hooks_dir.iterdir():
            if item.is_file():
                found.append(item)
    return sorted(set(found))


def verify_convenciones_scripts_shell(root_dir: Path | None = None) -> list[str]:
    """Valida ubicación, nombre, encabezados, modo estricto, Python inline y shellcheck."""
    root = root_dir or find_project_root()
    exceptions, errors = _load_exceptions("test_convenciones_scripts_shell")
    used: set[tuple[str, str]] = set()
    shellcheck_bin = shutil.which("shellcheck")

    for script in _scripts_en_repo(root):
        rel = script.relative_to(root).as_posix()
        if _match_exception(rel, exceptions, used):
            continue

        if rel.startswith(UBICACIONES_PROHIBIDAS):
            errors.append(f"[SCRIPT UBICACIÓN] '{rel}' no puede vivir en tmp/, data/ ni tests/.")
            continue

        if rel.endswith(".sh") and rel != "run.sh" and not rel.startswith(("scripts/", "deploy/")):
            errors.append(
                f"[SCRIPT UBICACIÓN] '{rel}' debe estar en scripts/, deploy/ o ser run.sh."
            )
            continue

        texto = script.read_text(encoding="utf-8")
        lineas = texto.splitlines()
        if not lineas:
            errors.append(f"[SCRIPT VACÍO] '{rel}' está vacío.")
            continue

        efectivas = [
            linea for linea in lineas if linea.strip() and not linea.lstrip().startswith("#")
        ]
        if len(efectivas) > MAX_LINEAS_EFECTIVAS:
            errors.append(
                f"[SCRIPT TAMAÑO] '{rel}' supera {MAX_LINEAS_EFECTIVAS} "
                f"líneas efectivas ({len(efectivas)})."
            )

        if "python -c" in texto or "python3 -c" in texto:
            errors.append(
                f"[SCRIPT PYTHON INLINE] '{rel}' usa python -c "
                "(mover lógica a infrastructure/cli/)."
            )
        if re.search(r"python3?\s+<<", texto):
            errors.append(
                f"[SCRIPT PYTHON INLINE] '{rel}' usa heredoc hacia Python "
                "(mover a infrastructure/cli/)."
            )

        header_ok = any(
            script.name in linea or rel in linea
            for linea in lineas[:10]
            if linea.lstrip().startswith("#")
        )
        if not header_ok:
            errors.append(
                f"[SCRIPT CABECERA] '{rel}' debe incluir su ruta/nombre en comentario de cabecera."
            )

        if rel.startswith("scripts/lib/"):
            if not lineas[0].startswith("# shellcheck shell=bash"):
                errors.append(f"[SCRIPT LIB] '{rel}' debe comenzar con '# shellcheck shell=bash'.")
            if re.search(r"^\s*set\s+-", texto, re.MULTILINE):
                errors.append(f"[SCRIPT LIB] '{rel}' no debe ejecutar 'set -' en una librería.")
            if re.search(r"^\s*exit\b", texto, re.MULTILINE):
                errors.append(f"[SCRIPT LIB] '{rel}' debe usar 'return' en lugar de 'exit'.")
        else:
            if rel.endswith(".sh") and not NOMBRE_VALIDO.match(script.name):
                errors.append(f"[SCRIPT NOMBRE] '{rel}' debe usar kebab-case ({script.name}).")
            if lineas[0] != "#!/usr/bin/env bash":
                errors.append(f"[SCRIPT SHEBANG] '{rel}' debe comenzar con '#!/usr/bin/env bash'.")
            if "set -euo pipefail" not in texto:
                errors.append(f"[SCRIPT ESTRICTO] '{rel}' debe incluir 'set -euo pipefail'.")

        if shellcheck_bin is not None:
            sc = subprocess.run(
                [shellcheck_bin, str(script)], capture_output=True, text=True, check=False
            )
            if sc.returncode != 0:
                errors.append(f"[SHELLCHECK] '{rel}' falló shellcheck:\n{sc.stdout.strip()}")

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def test_convenciones_scripts_shell() -> None:
    """Valida las convenciones de todos los scripts shell del repositorio."""
    errors = verify_convenciones_scripts_shell()
    assert not errors, "\n".join(errors)
