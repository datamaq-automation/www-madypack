# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/test_dinero.py
"""Dinero: monto, moneda e IVA explícito."""

from decimal import Decimal

import pytest
from src.domain.presupuestos.exceptions import MezclaDeIva
from src.domain.presupuestos.value_objects import Dinero


def test_suma_montos_con_el_mismo_iva() -> None:
    total = Dinero(Decimal("100"), con_iva=False) + Dinero(Decimal("50.5"), con_iva=False)
    assert total == Dinero(Decimal("150.5"), con_iva=False)


def test_no_suma_con_iva_con_sin_iva() -> None:
    with pytest.raises(MezclaDeIva):
        Dinero(Decimal("100"), con_iva=True) + Dinero(Decimal("100"), con_iva=False)


def test_solo_ars() -> None:
    with pytest.raises(ValueError, match="moneda no soportada"):
        Dinero(Decimal("1"), con_iva=False, moneda="USD")


def test_monto_negativo_falla() -> None:
    with pytest.raises(ValueError, match="no puede ser negativo"):
        Dinero(Decimal("-1"), con_iva=False)


def test_por_cantidad_multiplica_el_monto() -> None:
    assert Dinero(Decimal("12.5"), con_iva=False).por_cantidad(4) == Dinero(
        Decimal("50"), con_iva=False
    )


def test_por_cantidad_negativa_falla() -> None:
    with pytest.raises(ValueError, match="no puede ser negativa"):
        Dinero(Decimal("1"), con_iva=False).por_cantidad(-1)


def test_convierte_de_con_iva_a_neto_redondeando_a_centavos() -> None:
    neto = Dinero(Decimal("121"), con_iva=True).sin_iva(Decimal("0.21"))
    assert neto == Dinero(Decimal("100.00"), con_iva=False)


def test_convierte_de_neto_a_con_iva() -> None:
    bruto = Dinero(Decimal("100"), con_iva=False).con_iva_incluido(Decimal("0.21"))
    assert bruto == Dinero(Decimal("121.00"), con_iva=True)


def test_convertir_a_lo_mismo_no_cambia_el_monto() -> None:
    neto = Dinero(Decimal("100"), con_iva=False)
    assert neto.sin_iva(Decimal("0.21")) is neto
