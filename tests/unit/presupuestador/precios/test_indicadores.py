# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_indicadores.py
"""Contribución y ganancia: monto y porcentajes con su base. Datos sintéticos."""

from decimal import Decimal

from src.domain.precios.entities import (
    margen_de_contribucion,
    margen_de_ganancia,
)


def test_la_contribucion_resta_el_costo_variable_y_da_porcentajes_con_su_base() -> None:
    c = margen_de_contribucion(Decimal("13"), Decimal("10"))
    assert c is not None
    assert c.monto == Decimal("3")
    assert c.porcentaje_sobre_precio() == Decimal("3") / Decimal("13")
    assert c.porcentaje_sobre_costo() == Decimal("0.3")


def test_la_ganancia_resta_el_costo_completo_y_es_distinta_de_la_contribucion() -> None:
    g = margen_de_ganancia(Decimal("13"), Decimal("11"))
    assert g is not None
    assert g.monto == Decimal("2")
    assert g.porcentaje_sobre_costo() == Decimal("2") / Decimal("11")


def test_sin_costo_el_indicador_es_pendiente_y_no_cero() -> None:
    assert margen_de_contribucion(Decimal("13"), None) is None
    assert margen_de_ganancia(None, Decimal("10")) is None
    assert margen_de_ganancia(Decimal("13"), Decimal("0")) is None


def test_con_margen_cero_la_contribucion_es_positiva_y_la_ganancia_es_cero() -> None:
    # Costo variable 8, costo completo 10, precio sin margen igual al costo completo. Sintéticos.
    c = margen_de_contribucion(Decimal("10"), Decimal("8"))
    g = margen_de_ganancia(Decimal("10"), Decimal("10"))
    assert c is not None and g is not None
    assert c.monto == Decimal("2")
    assert g.monto == Decimal("0")


def test_con_margen_treinta_por_ciento_los_dos_montos_se_separan() -> None:
    # Precio 13 (costo completo 10 por 1,30). Contribucion 13 menos 8 = 5; ganancia 13 menos 10 = 3.
    c = margen_de_contribucion(Decimal("13"), Decimal("8"))
    g = margen_de_ganancia(Decimal("13"), Decimal("10"))
    assert c is not None and g is not None
    assert c.monto == Decimal("5")
    assert g.monto == Decimal("3")
    assert c.monto != g.monto
