# SPDX-License-Identifier: AGPL-3.0-or-later
"""El job desplegar-staging de .github/workflows/ci.yml tiene la compuerta del instalador (#68).

Se lee el YAML real del repo. Ningún test toca GitHub ni un servidor.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[3]
CI = RAIZ / ".github" / "workflows" / "ci.yml"


def _flujo() -> dict[str, Any]:
    cargado: dict[str, Any] = yaml.safe_load(CI.read_text(encoding="utf-8"))
    return cargado


def _pasos_staging() -> list[dict[str, Any]]:
    pasos: list[dict[str, Any]] = _flujo()["jobs"]["desplegar-staging"]["steps"]
    return pasos


def _indice(pasos: list[dict[str, Any]], predicado: Callable[[dict[str, Any]], bool]) -> int:
    for i, paso in enumerate(pasos):
        if predicado(paso):
            return i
    raise AssertionError("no se encontró el paso esperado")


def _es_verificacion(paso: dict[str, Any]) -> bool:
    return "verificar-instalador.sh" in str(paso.get("run", ""))


def _es_checkout(paso: dict[str, Any]) -> bool:
    return str(paso.get("uses", "")).startswith("actions/checkout@")


def _es_envio(paso: dict[str, Any]) -> bool:
    return "ssh -p" in str(paso.get("run", ""))


def test_el_job_sigue_apagado_por_variable() -> None:
    condicion = str(_flujo()["jobs"]["desplegar-staging"]["if"])
    assert "vars.STAGING_DEPLOY_HABILITADO == 'true'" in condicion


def test_la_compuerta_corre_antes_del_envio_por_ssh() -> None:
    pasos = _pasos_staging()
    i_verificacion = _indice(pasos, _es_verificacion)
    i_envio = _indice(pasos, _es_envio)
    assert i_verificacion < i_envio


def test_la_compuerta_lee_el_sha_de_la_variable_del_repo_y_falla_cerrada() -> None:
    pasos = _pasos_staging()
    paso = pasos[_indice(pasos, _es_verificacion)]
    assert paso["env"]["STAGING_INSTALADOR_SHA256"] == "${{ vars.STAGING_INSTALADOR_SHA256 }}"
    script = paso["run"]
    assert "set -euo pipefail" in script
    assert 'if [ -z "$STAGING_INSTALADOR_SHA256" ]' in script
    assert '--commit "$GITHUB_SHA"' in script
    assert '--sha256 "$STAGING_INSTALADOR_SHA256"' in script


def test_el_checkout_va_antes_de_la_verificacion() -> None:
    pasos = _pasos_staging()
    i_checkout = _indice(pasos, _es_checkout)
    i_verificacion = _indice(pasos, _es_verificacion)
    assert i_checkout < i_verificacion


def test_el_checkout_no_persiste_credenciales() -> None:
    pasos = _pasos_staging()
    paso = pasos[_indice(pasos, _es_checkout)]
    assert paso["with"]["persist-credentials"] is False
