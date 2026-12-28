# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/financieros/test_gastos_financieros.py
"""Gastos financieros: adaptador vacío pendiente y división por bolsa. Valores ficticios."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.costeo.entities import FuenteDeGastosFinancierosVacia
from src.domain.costeo.ports import GastosFinancierosRepository
from src.domain.costeo.services import financieros_por_bolsa

DESDE = date(2025, 12, 1)
HASTA = date(2026, 11, 30)


def test_el_adaptador_vacio_es_pendiente_y_nunca_cero() -> None:
    fuente: GastosFinancierosRepository = FuenteDeGastosFinancierosVacia()
    assert fuente.importe_mensual(DESDE, HASTA) is None


def test_el_importe_se_divide_por_las_bolsas_del_mes() -> None:
    assert financieros_por_bolsa(Decimal("700"), Decimal("100")) == Decimal("7.00")


def test_el_redondeo_es_a_centavo_mitad_hacia_arriba() -> None:
    assert financieros_por_bolsa(Decimal("1"), Decimal("3")) == Decimal("0.33")
    assert financieros_por_bolsa(Decimal("1"), Decimal("8")) == Decimal("0.13")


def test_sin_importe_o_sin_capacidad_queda_pendiente() -> None:
    assert financieros_por_bolsa(None, Decimal("100")) is None
    assert financieros_por_bolsa(Decimal("700"), None) is None


def test_un_importe_negativo_se_rechaza() -> None:
    with pytest.raises(ValueError):
        financieros_por_bolsa(Decimal("-1"), Decimal("100"))


@pytest.mark.parametrize("bolsas", [Decimal(0), Decimal(-5)])
def test_la_capacidad_debe_ser_positiva(bolsas: Decimal) -> None:
    with pytest.raises(ValueError):
        financieros_por_bolsa(Decimal("700"), bolsas)
