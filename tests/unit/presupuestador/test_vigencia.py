# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/test_vigencia.py
"""Vigencia: emisión y vencimiento del presupuesto."""

from datetime import date

import pytest
from src.domain.presupuestos.value_objects import Vigencia


def test_vigente_entre_emision_y_vencimiento_inclusive() -> None:
    v = Vigencia(emitido=date(2026, 11, 1), vence=date(2026, 11, 30))
    assert v.vigente_en(date(2026, 11, 1))
    assert v.vigente_en(date(2026, 11, 30))
    assert not v.vigente_en(date(2026, 12, 1))
    assert not v.vigente_en(date(2026, 10, 31))


def test_vencimiento_anterior_a_la_emision_falla() -> None:
    with pytest.raises(ValueError, match="vencimiento"):
        Vigencia(emitido=date(2026, 11, 2), vence=date(2026, 11, 1))
