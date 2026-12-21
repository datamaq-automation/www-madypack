# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_ci_staging.py
"""CD manual a staging desde GitHub Actions (aprobado por el dueño, 14/12/2026).

Reglas que se verifican sobre los YAML de .github/workflows/ (sin tocar GitHub ni un servidor):
- desplegar-staging.yml solo se dispara a mano y su job «rama» falla fuera de develop;
- el job que despliega corre en el environment «staging» (aprobación del dueño);
- ningún job sin environment usa secretos;
- ssh solo con StrictHostKeyChecking=yes, nunca =no;
- ci.yml no tiene jobs con ssh ni con secretos.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = RAIZ / ".github" / "workflows"
STAGING = WORKFLOWS_DIR / "desplegar-staging.yml"
CI = WORKFLOWS_DIR / "ci.yml"


def _cargar(ruta: Path) -> dict[str, Any]:
    cargado: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return cargado


def _disparadores(flujo: dict[Any, Any]) -> dict[str, Any]:
    # PyYAML lee la clave «on» como booleano True (YAML 1.1); se aceptan las dos formas.
    return dict(flujo["on"] if "on" in flujo else flujo[True])


def _workflows() -> list[tuple[Path, dict[str, Any]]]:
    archivos = sorted(WORKFLOWS_DIR.glob("*.yml")) + sorted(WORKFLOWS_DIR.glob("*.yaml"))
    assert archivos, "No se encontraron workflows en .github/workflows/"
    return [(ruta, _cargar(ruta)) for ruta in archivos]


def test_desplegar_staging_solo_se_dispara_a_mano() -> None:
    assert set(_disparadores(_cargar(STAGING))) == {"workflow_dispatch"}


def test_el_job_rama_falla_fuera_de_develop_y_ci_espera_por_el() -> None:
    jobs = _cargar(STAGING)["jobs"]
    assert "rama" in jobs and not jobs["rama"].get("needs"), "falta el job rama, sin dependencias"
    texto = json.dumps(jobs["rama"]["steps"])
    assert "refs/heads/develop" in texto and "exit 1" in texto
    assert "rama" in jobs["ci"].get("needs", []), "ci tiene que esperar a rama"


def test_el_job_que_despliega_usa_el_environment_staging() -> None:
    jobs = _cargar(STAGING)["jobs"]
    assert jobs["desplegar"].get("environment") == "staging"


def test_ningun_job_sin_environment_usa_secretos() -> None:
    for ruta, flujo in _workflows():
        for nombre_job, job in flujo.get("jobs", {}).items():
            if "environment" in job:
                continue
            assert "secrets." not in json.dumps(job), (
                f"{ruta.name}:{nombre_job} usa secretos sin environment"
            )


def test_strict_host_key_checking_es_yes_y_nunca_no() -> None:
    for ruta, _ in _workflows():
        texto = ruta.read_text(encoding="utf-8")
        assert "StrictHostKeyChecking=no" not in texto, f"{ruta.name} tiene =no"
    assert "StrictHostKeyChecking=yes" in STAGING.read_text(encoding="utf-8")


def test_ci_yml_no_tiene_ssh_ni_secretos() -> None:
    for nombre_job, job in _cargar(CI).get("jobs", {}).items():
        texto = json.dumps(job)
        assert "secrets." not in texto, f"ci.yml:{nombre_job} usa secretos"
        assert "ssh " not in texto and "ssh -" not in texto, f"ci.yml:{nombre_job} usa ssh"


def test_ci_yml_es_reutilizable_sin_entradas() -> None:
    llamada = _disparadores(_cargar(CI))["workflow_call"] or {}
    assert "inputs" not in llamada and "secrets" not in llamada


def test_todos_los_checkouts_no_persisten_credenciales() -> None:
    """Todo step con actions/checkout debe fijar persist-credentials: false."""
    for ruta, flujo in _workflows():
        for nombre_job, job in flujo.get("jobs", {}).items():
            for paso in job.get("steps", []):
                if str(paso.get("uses", "")).startswith("actions/checkout@"):
                    assert paso.get("with", {}).get("persist-credentials") is False, (
                        f"{ruta.name}:{nombre_job} tiene checkout sin persist-credentials: false"
                    )


def test_ci_y_paquete_reusan_run_previo_con_fallback() -> None:
    jobs = _cargar(STAGING)["jobs"]
    assert "ci_verde" in jobs["rama"].get("outputs", {})
    assert "paquete_run_id" in jobs["rama"].get("outputs", {})
    assert "ci_verde != 'true'" in jobs["ci"].get("if", "")
    assert "paquete_run_id == ''" in jobs["paquete"].get("if", "")
    assert "needs.paquete.result == 'skipped'" in jobs["desplegar"].get("if", "")
