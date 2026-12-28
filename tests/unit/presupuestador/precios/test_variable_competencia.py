# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_variable_competencia.py
"""Variable de competencia: sin banda no ajusta; con banda, falla hasta fijar la fórmula."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.precios.entities import BandaDeReferencia, Clave
from src.domain.precios.value_objects import VariableCompetencia

CLAVE = Clave("12,5 x 8 x 19 cm", "Kraft marrón", 1000)
FECHA = date(2026, 12, 1)


class _SinBanda:
    def banda(self, clave: Clave, fecha: date) -> None:
        return None


class _ConBanda:
    def banda(self, clave: Clave, fecha: date) -> BandaDeReferencia:
        return BandaDeReferencia(clave, Decimal("90"), Decimal("110"), 6, "ejemplo", fecha)


def test_sin_banda_la_variable_no_ajusta() -> None:
    variable = VariableCompetencia(CLAVE, _SinBanda(), FECHA)
    assert variable.ajuste({"precio_propio": Decimal("100")}) is None


def test_con_banda_la_formula_pendiente_falla_en_vez_de_ajustar() -> None:
    variable = VariableCompetencia(CLAVE, _ConBanda(), FECHA)
    with pytest.raises(NotImplementedError):
        variable.ajuste({"precio_propio": Decimal("100")})


def test_la_variable_declara_su_nombre_y_lo_que_necesita() -> None:
    variable = VariableCompetencia(CLAVE, _SinBanda(), FECHA)
    assert variable.nombre == "competencia"
    assert variable.necesita == frozenset({"precio_propio"})
