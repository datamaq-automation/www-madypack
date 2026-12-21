# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_pegamento.py
"""Pegamento por bolsa con parámetros ficticios."""

from decimal import Decimal

import pytest
from src.domain.compartido.value_objects import FormatoBolsa
from src.domain.costeo.services import costo_pegamento, gramos_de_pegamento, superficie_encolada_cm2
from src.domain.costeo.value_objects import FONDO, SOLAPA


class PegamentoFalso:
    def cobertura_g_m2(self, aplicacion: str) -> Decimal:
        return Decimal(10)

    def precio_del_kilo_de_pegamento(self, aplicacion: str) -> Decimal:
        return {SOLAPA: Decimal(2), FONDO: Decimal(4)}[aplicacion]


def _formato() -> FormatoBolsa:
    return FormatoBolsa.desde_mm(300, 410, 120, 100, "marron")


def test_superficie_de_solapa_y_fondo() -> None:
    assert superficie_encolada_cm2(_formato(), SOLAPA, Decimal(3)) == Decimal(147)
    assert superficie_encolada_cm2(_formato(), FONDO, Decimal(3)) == Decimal(360)


def test_gramos_por_cobertura() -> None:
    # 147 cm² = 0,0147 m² x 10 g/m²
    assert gramos_de_pegamento(_formato(), SOLAPA, Decimal(3), PegamentoFalso()) == Decimal("0.147")


def test_costo_suma_solapa_y_fondo() -> None:
    # solapa 0,147 g a 2/kg + fondo 0,36 g a 4/kg
    assert costo_pegamento(_formato(), Decimal(3), PegamentoFalso()) == Decimal("0.001734")


def test_aplicacion_desconocida_falla() -> None:
    with pytest.raises(ValueError):
        superficie_encolada_cm2(_formato(), "manija", Decimal(3))
