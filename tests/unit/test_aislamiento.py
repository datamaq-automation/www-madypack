# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_aislamiento.py
"""La suite no depende del `.env` ni de las variables del usuario (Issue #240, ítem 1)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from src.infrastructure.settings import config

# Lo único que `./scripts/ci.sh` deja pasar con `env -i`. Si agregás una variable al script,
# agregala acá: es lo que la suite puede ver. Las últimas cuatro las ponen pytest y coverage.
PERMITIDAS = frozenset(
    {
        # Las pone pytest-xdist en sus workers (-n auto), no el usuario.
        "PYTEST_XDIST_WORKER",
        "PYTEST_XDIST_WORKER_COUNT",
        "PYTEST_XDIST_TESTRUNUID",
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "PYTHONDONTWRITEBYTECODE",
        "COVERAGE_FILE",
        "MADY_CI_AISLADO",
        "MADY_CI_ESTRICTO",
        "PYTEST_CURRENT_TEST",
        "PYTEST_VERSION",
        "COVERAGE_RUN",
        # Tamaño de terminal que exportan las herramientas del runner, no configuración del usuario.
        "COLUMNS",
        "LINES",
    }
)


def test_el_env_local_no_se_lee_por_defecto() -> None:
    assert not (config.RUTA_ENV / ".env").exists()
    assert config.RUTA_ENV != config.RAIZ_REPO


@pytest.mark.skipif(
    os.environ.get("MADY_CI_AISLADO") != "1", reason="solo en la corrida aislada de ci.sh"
)
def test_el_entorno_de_la_corrida_aislada_solo_tiene_lo_permitido() -> None:
    sobran = sorted(set(os.environ) - PERMITIDAS)
    assert sobran == [], f"la suite ve variables del usuario: {sobran}"


def test_cargar_ajustes_sin_env_ni_variables_exige_el_secreto_de_produccion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """El caso de #238: con ENTORNO=prod y sin SECRETO_IP, la configuración por defecto falla.
    Un test que la llame sin fijar el entorno solo pasa por el .env de quien lo corre."""
    monkeypatch.setenv("ENTORNO", "prod")
    monkeypatch.delenv("SECRETO_IP", raising=False)
    with pytest.raises(ValueError, match="SECRETO_IP"):
        config.cargar_ajustes()
