# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/conftest.py
"""Aislamiento de la suite respecto de la configuración local (Issue #240, ítem 1).

Ningún test puede depender del `.env` de quien lo corre: ese archivo no está versionado y
un test que solo pasa con él falla en un checkout limpio. Por eso, antes de todo, la búsqueda del
`.env` por defecto apunta a una carpeta vacía. Un test que necesite configuración la pasa por
`monkeypatch.setenv` o por `cargar_ajustes(archivo)` con un archivo propio en `tmp_path`.

Las variables de entorno se aíslan en `./scripts/ci.sh` con `env -i` (ver ese script) y esa
corrida declara `MADY_CI_AISLADO=1`; `tests/test_aislamiento.py` comprueba que no entró nada más.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from src.infrastructure.settings import config

from tests.unit.estricto import pytest_runtest_makereport as pytest_runtest_makereport


@pytest.fixture(autouse=True, scope="session")
def _sin_env_local(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    vacia = tmp_path_factory.mktemp("sin-env-local")
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(config, "RUTA_ENV", vacia)
        yield


@pytest.fixture(autouse=True)
def _sin_espera_de_reintento(monkeypatch: pytest.MonkeyPatch) -> None:
    """El reintento del mail a MadyPack espera unos segundos en producción. En las pruebas, nada."""
    from src.application.cotizaciones.use_cases import envio_mails

    monkeypatch.setattr(envio_mails, "ESPERA_REINTENTO_SEG", 0.0)
