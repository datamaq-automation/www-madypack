# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/estricto.py
"""En CI_ESTRICTO un test saltado por falta de una herramienta es un fallo (#493, épica mady#14).

`./scripts/ci.sh` con `CI_ESTRICTO=1` declara `MADY_CI_ESTRICTO=1` a la suite. Sin ese modo, los
`skipif` por herramienta ausente (node, awk, age, visudo, Apache, eslint) siguen saltando con su
motivo, como siempre; con el modo, el «verde» no puede esconder pruebas que no corrieron. Los skips
por otra causa (variables de MySQL, permisos POSIX, corrida no aislada) no se tocan.
"""

from __future__ import annotations

import os
import re
from collections.abc import Generator
from typing import Any

import pytest

_HERRAMIENTA_AUSENTE = re.compile(
    r"no est[aá] instalado|no hay apache|falta (node|openssl)|npm ci", re.IGNORECASE
)


def es_skip_por_herramienta(motivo: str) -> bool:
    return _HERRAMIENTA_AUSENTE.search(motivo) is not None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, Any, None]:
    resultado: Any = yield
    informe = resultado.get_result()
    if os.environ.get("MADY_CI_ESTRICTO") != "1" or not informe.skipped:
        return
    if hasattr(informe, "wasxfail") or not isinstance(informe.longrepr, tuple):
        return
    motivo = str(informe.longrepr[2])
    if es_skip_por_herramienta(motivo):
        informe.outcome = "failed"
        informe.longrepr = f"CI_ESTRICTO: la prueba se saltó por una herramienta ausente: {motivo}"
