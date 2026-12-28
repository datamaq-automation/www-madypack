# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_umbral_cobertura.py
"""El umbral de cobertura del gate solo sube (Issue #240, ítem 3)."""

from __future__ import annotations

import tomllib
from pathlib import Path

PISO = 93  # El valor con que se creó el umbral. Para subirlo, subí este número y el de pyproject.


def test_el_umbral_de_cobertura_existe_y_no_baja_del_piso() -> None:
    ruta = Path(__file__).resolve().parents[2] / "pyproject.toml"
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    umbral = datos["tool"]["coverage"]["report"]["fail_under"]
    assert umbral >= PISO, f"el umbral de cobertura bajó de {PISO} a {umbral}"
