# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/dominio/test_costo_por_variante.py
"""Costo por variante: manijas e impresión como costos distintos. Valores de ejemplo, no reales."""

from decimal import Decimal

import pytest
from src.domain.costeo.services import costo_de_variante

MANIJAS = Decimal("3")
IMPRESION = Decimal("5")


def test_la_variante_lisa_sin_manijas_no_paga_nada() -> None:
    assert costo_de_variante("SML", costo_manijas=None, costo_impresion=None) == Decimal("0")


def test_con_manijas_suma_manijas_y_con_impresion_suma_impresion() -> None:
    assert costo_de_variante("CML", costo_manijas=MANIJAS, costo_impresion=None) == MANIJAS
    assert costo_de_variante("SMI", costo_manijas=None, costo_impresion=IMPRESION) == IMPRESION
    assert (
        costo_de_variante("CMI", costo_manijas=MANIJAS, costo_impresion=IMPRESION)
        == MANIJAS + IMPRESION
    )


def test_falta_el_costo_de_un_elemento_que_la_variante_lleva_y_queda_pendiente() -> None:
    assert costo_de_variante("CML", costo_manijas=None, costo_impresion=None) is None
    assert costo_de_variante("SMI", costo_manijas=None, costo_impresion=None) is None


def test_un_costo_que_la_variante_no_lleva_no_hace_pendiente() -> None:
    assert costo_de_variante("SML", costo_manijas=None, costo_impresion=IMPRESION) == Decimal("0")


@pytest.mark.parametrize("sufijo", ["XML", "SMX", "SM", "SMLL"])
def test_un_sufijo_invalido_falla(sufijo: str) -> None:
    with pytest.raises(ValueError):
        costo_de_variante(sufijo, costo_manijas=MANIJAS, costo_impresion=IMPRESION)
