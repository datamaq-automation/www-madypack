# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_deploy.py
"""Validación de configuraciones de despliegue y ausencia de secretos."""

from __future__ import annotations

import re
from pathlib import Path

from tests.test_architecture import (
    _expired_exception_errors,
    _load_exceptions,
    _match_exception,
    find_project_root,
)

ARCHIVOS_PERMITIDOS_SIN_EJEMPLO = frozenset(
    {
        "LEEME.md",
        "README.md",
        "configuracion-y-verificacion.md",
        "corte-y-respaldos.md",
        "tareas-programadas.md",
    }
)
EXTENSIONES_CONFIG = frozenset(
    {".conf", ".service", ".timer", ".env", ".yml", ".yaml", ".json", ".ini"}
)
SECRET_PATTERN = re.compile(
    r"(?:"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
    r"|sk_live_[A-Za-z0-9]{12,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|\b(?:password|passwd|secret|api_key|token)[ \t]*[:=][ \t]*"
    r"['\"]?(?!__|\{|<|\$\{)[A-Za-z0-9_\-./+=]{8,}"
    r")",
    re.IGNORECASE,
)


def verify_deploy_sin_config_real_ni_secretos(root_dir: Path | None = None) -> list[str]:
    """Verifica que deploy/ solo contenga *.ejemplo para configs, sin secretos reales."""
    root = root_dir or find_project_root()
    deploy_dir = root / "deploy"
    if not deploy_dir.exists():
        return []

    exceptions, errors = _load_exceptions("test_deploy_sin_config_real_ni_secretos")
    used: set[tuple[str, str]] = set()

    for item in sorted(deploy_dir.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(root).as_posix()
        if _match_exception(rel, exceptions, used):
            continue

        is_ejemplo = item.name.endswith(".ejemplo")
        is_script = item.suffix == ".sh"
        is_doc = item.name in ARCHIVOS_PERMITIDOS_SIN_EJEMPLO

        if (
            not is_ejemplo
            and not is_script
            and not is_doc
            and (item.suffix in EXTENSIONES_CONFIG or item.name.startswith("sudoers"))
        ):
            errors.append(
                f"[DEPLOY CONFIG] '{rel}' debe ser una plantilla '*.ejemplo' "
                "con marcadores, no configuración real."
            )

        texto = item.read_text(encoding="utf-8", errors="replace")
        if SECRET_PATTERN.search(texto):
            errors.append(
                f"[DEPLOY SECRETO] '{rel}' parece contener un secreto o credencial real "
                "(usar marcadores __NOMBRE__)."
            )

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def test_deploy_sin_config_real_ni_secretos() -> None:
    """En deploy/ solo van plantillas .ejemplo con marcadores, scripts .sh y documentación."""
    errors = verify_deploy_sin_config_real_ni_secretos()
    assert not errors, "\n".join(errors)
