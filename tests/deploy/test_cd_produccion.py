# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_cd_produccion.py
"""CD manual a producción desde GitHub Actions (decisión del dueño, 14/12/2026).

Se verifican los YAML de .github/workflows/ (sin tocar GitHub ni un servidor):
- desplegar-produccion.yml solo se dispara a mano (workflow_dispatch);
- el job que usa secretos PROD_* corre en el environment «produccion» (aprobación del dueño);
- la compuerta exige main y una etiqueta anotada vYYYY.MM.DD (o vYYYY.MM.DD-N);
- ssh solo con StrictHostKeyChecking=yes, nunca =no;
- cada secreto vive en su workflow: PROD_* solo en producción, STAGING_* solo en staging.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = RAIZ / ".github" / "workflows"
PRODUCCION = WORKFLOWS_DIR / "desplegar-produccion.yml"
STAGING = WORKFLOWS_DIR / "desplegar-staging.yml"


def _cargar(ruta: Path) -> dict[str, Any]:
    cargado: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return cargado


def _disparadores(flujo: dict[Any, Any]) -> dict[str, Any]:
    # PyYAML lee la clave «on» como booleano True (YAML 1.1); se aceptan las dos formas.
    return dict(flujo["on"] if "on" in flujo else flujo[True])


def _workflows() -> list[tuple[Path, str]]:
    archivos = sorted(WORKFLOWS_DIR.glob("*.yml")) + sorted(WORKFLOWS_DIR.glob("*.yaml"))
    assert archivos, "No se encontraron workflows en .github/workflows/"
    return [(ruta, ruta.read_text(encoding="utf-8")) for ruta in archivos]


def test_desplegar_produccion_solo_se_dispara_a_mano() -> None:
    assert set(_disparadores(_cargar(PRODUCCION))) == {"workflow_dispatch"}


def test_la_compuerta_exige_main_y_etiqueta_anotada() -> None:
    jobs = _cargar(PRODUCCION)["jobs"]
    compuerta = jobs["compuertas"]
    texto = json.dumps(compuerta["steps"])
    assert "refs/heads/main" in texto, "la compuerta tiene que exigir main"
    assert "git tag --points-at HEAD" in texto
    crudo = PRODUCCION.read_text(encoding="utf-8")
    assert r"^v[0-9]{4}\.[0-9]{2}\.[0-9]{2}(-[0-9]+)?$" in crudo, (
        "falta la regla de la etiqueta vYYYY.MM.DD(-N)"
    )
    assert 'cat-file -t "refs/tags/$t")" = "tag"' in crudo, "la etiqueta tiene que ser anotada"
    assert "needs" in jobs["ci"] and "compuertas" in jobs["ci"]["needs"]


def test_el_job_con_secretos_prod_usa_el_environment_produccion() -> None:
    jobs = _cargar(PRODUCCION)["jobs"]
    for nombre_job, job in jobs.items():
        if "secrets.PROD_" in json.dumps(job):
            assert job.get("environment") == "produccion", (
                f"{nombre_job} usa secretos PROD_* sin environment produccion"
            )


def test_strict_host_key_checking_es_yes_y_nunca_no() -> None:
    for ruta, texto in _workflows():
        assert "StrictHostKeyChecking=no" not in texto, f"{ruta.name} tiene =no"
    assert "StrictHostKeyChecking=yes" in PRODUCCION.read_text(encoding="utf-8")


def test_cada_secreto_vive_en_su_workflow() -> None:
    for ruta, texto in _workflows():
        if ruta != PRODUCCION:
            assert "PROD_" not in texto, f"{ruta.name} menciona PROD_*"
        if ruta != STAGING:
            assert "STAGING_" not in texto, f"{ruta.name} menciona STAGING_*"


def test_ci_y_paquete_reusan_run_previo_con_fallback() -> None:
    jobs = _cargar(PRODUCCION)["jobs"]
    assert "ci_verde" in jobs["compuertas"].get("outputs", {})
    assert "paquete_run_id" in jobs["compuertas"].get("outputs", {})
    assert "ci_verde != 'true'" in jobs["ci"].get("if", "")
    assert "paquete_run_id == ''" in jobs["paquete"].get("if", "")
    assert "needs.paquete.result == 'skipped'" in jobs["desplegar"].get("if", "")
