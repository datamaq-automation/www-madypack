# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/conftest.py
"""Fixtures de las pruebas de frontend."""

from __future__ import annotations

import os
import shutil

import pytest


@pytest.fixture
def node_disponible() -> None:
    """Las pruebas de JS con Node no pueden saltearse en CI: si falta Node, fallan.

    Fuera de CI, sin Node, se saltan (para correrlas en una máquina sin Node).
    """
    if shutil.which("node") is not None:
        return
    if os.environ.get("CI") == "true":
        pytest.fail("node no está instalado en CI: las pruebas de JS no pueden saltearse")
    pytest.skip("node no está instalado")
