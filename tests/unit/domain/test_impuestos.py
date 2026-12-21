# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_impuestos.py
"""Desglose de IVA: neto, alícuota, IVA y total. Valores de ejemplo, NO son precios reales."""

from decimal import Decimal

from src.domain.cotizaciones.value_objects import DesgloseIva

# Ejemplo (ficticio): neto 10 000,00; alícuota 21 % (parámetro, confirmar con el contador).
EJEMPLO_NETO = Decimal("10000.00")
EJEMPLO_ALICUOTA = Decimal("0.21")


def test_con_alicuota_el_iva_y_el_total_salen_del_neto() -> None:
    d = DesgloseIva.desde_neto(EJEMPLO_NETO, EJEMPLO_ALICUOTA)
    assert d.neto == Decimal("10000.00")
    assert d.alicuota == Decimal("0.21")
    assert d.iva == Decimal("2100.00")
    assert d.total == Decimal("12100.00")


def test_el_iva_se_redondea_a_centavos_y_se_aplica_sobre_el_neto() -> None:
    d = DesgloseIva.desde_neto(Decimal("0.05"), Decimal("0.21"))
    assert d.iva == Decimal("0.01")  # 0,0105 -> 0,01, mitad hacia arriba desde 0,0105
    assert d.total == Decimal("0.06")


def test_sin_alicuota_el_iva_y_el_total_quedan_pendientes() -> None:
    d = DesgloseIva.desde_neto(EJEMPLO_NETO, None)
    assert (d.neto, d.iva, d.total, d.alicuota) == (EJEMPLO_NETO, None, None, None)


def test_sin_neto_no_hay_nada() -> None:
    d = DesgloseIva.desde_neto(None, EJEMPLO_ALICUOTA)
    assert (d.neto, d.iva, d.total) == (None, None, None)


def test_neto_o_alicuota_negativos_se_rechazan() -> None:
    import pytest

    with pytest.raises(ValueError):
        DesgloseIva.desde_neto(Decimal("-1"), EJEMPLO_ALICUOTA)
    with pytest.raises(ValueError):
        DesgloseIva.desde_neto(EJEMPLO_NETO, Decimal("-0.1"))
