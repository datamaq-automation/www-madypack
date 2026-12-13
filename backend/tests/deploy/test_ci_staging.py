# SPDX-License-Identifier: AGPL-3.0-or-later
"""Garantía de CD estrictamente manual: ningún workflow de GitHub Actions despliega.

Se leen los YAML reales de .github/workflows/. Ningún test toca GitHub ni un servidor.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[3]
WORKFLOWS_DIR = RAIZ / ".github" / "workflows"


def _workflows() -> list[tuple[Path, dict[str, Any]]]:
    archivos = sorted(WORKFLOWS_DIR.glob("*.yml")) + sorted(WORKFLOWS_DIR.glob("*.yaml"))
    assert archivos, "No se encontraron workflows en .github/workflows/"
    resultado: list[tuple[Path, dict[str, Any]]] = []
    for ruta in archivos:
        cargado: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8"))
        resultado.append((ruta, cargado))
    return resultado


def test_no_hay_jobs_de_despliegue_en_github_actions() -> None:
    """Ningún workflow puede contener jobs de despliegue ni triggers hacia servidores."""
    for ruta, flujo in _workflows():
        jobs = flujo.get("jobs", {})
        for nombre_job in jobs:
            assert "desplegar" not in nombre_job.lower(), (
                f"{ruta.name} contiene el job de despliegue '{nombre_job}'; el CD es manual"
            )
            assert "deploy" not in nombre_job.lower(), (
                f"{ruta.name} contiene el job de despliegue '{nombre_job}'; el CD es manual"
            )


def test_ningun_workflow_usa_ssh_ni_secretos_de_despliegue() -> None:
    """Ningún workflow puede invocar ssh/scp ni referenciar secretos o variables de despliegue."""
    prohibidos = ("ssh -p", "scp ", "STAGING_SSH_KEY", "STAGING_DEPLOY_HABILITADO")
    for ruta, _ in _workflows():
        texto = ruta.read_text(encoding="utf-8")
        for patron in prohibidos:
            assert patron not in texto, (
                f"{ruta.name} contiene '{patron}'; el CD es estrictamente manual"
            )


def test_todos_los_checkouts_no_persisten_credenciales() -> None:
    """Todo step con actions/checkout debe fijar persist-credentials: false."""
    for ruta, flujo in _workflows():
        for nombre_job, job in flujo.get("jobs", {}).items():
            for paso in job.get("steps", []):
                if str(paso.get("uses", "")).startswith("actions/checkout@"):
                    assert paso.get("with", {}).get("persist-credentials") is False, (
                        f"{ruta.name}:{nombre_job} tiene checkout sin persist-credentials: false"
                    )
