"""Contribución y ganancia: monto y porcentajes con su base. Datos sintéticos."""

from decimal import Decimal

from presupuestador.precios.dominio.indicadores import (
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
