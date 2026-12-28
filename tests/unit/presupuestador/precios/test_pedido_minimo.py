# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_pedido_minimo.py
"""Pedido mínimo por costo de oportunidad. Números ficticios: ningún dato real."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.precios.events import (
    TarifaDosPartes,
    cargo_fijo_por_pedido,
    pedido_minimo,
    techo_de_oportunidad,
    version_tarifa,
)

D = Decimal
BASE = {
    "margen_unitario": D("2"),
    "costo_unitario": D("10"),
    "tasa_mensual_de_capital": D("0.02"),
    "meses_en_stock": D("3"),
    "costo_fijo_por_pedido": D("700"),
    "costo_de_oportunidad_por_pedido": D("300"),
}


def test_con_datos_completos_da_el_minimo_cerrado() -> None:
    # denominador = 2 - 10 x 0,02 x 3 = 1,4; exigido = 1000; ceil(1000 / 1,4) = 715
    assert pedido_minimo(**BASE) == 715


@pytest.mark.parametrize(
    "dato",
    [
        "margen_unitario",
        "costo_unitario",
        "tasa_mensual_de_capital",
        "meses_en_stock",
        "costo_fijo_por_pedido",
        "costo_de_oportunidad_por_pedido",
    ],
)
def test_sin_un_dato_no_hay_numero(dato: str) -> None:
    assert pedido_minimo(**{**BASE, dato: None}) is None


def test_si_el_stock_se_come_todo_el_margen_no_hay_minimo() -> None:
    # denominador = 2 - 10 x 0,1 x 3 = -1: ningún pedido cubre el costo de oportunidad
    assert pedido_minimo(**{**BASE, "tasa_mensual_de_capital": D("0.1")}) is None


def test_sin_costos_por_pedido_el_minimo_es_uno() -> None:
    sin_costos = {**BASE, "costo_fijo_por_pedido": D(0), "costo_de_oportunidad_por_pedido": D(0)}
    assert pedido_minimo(**sin_costos) == 1


def test_costos_negativos_se_rechazan() -> None:
    with pytest.raises(ValueError):
        pedido_minimo(**{**BASE, "costo_fijo_por_pedido": D("-1")})


def test_el_total_es_f_mas_v_por_cantidad() -> None:
    tarifa = TarifaDosPartes(cargo_fijo=D("15000"), precio_variable=D("20"))
    assert tarifa.total(1000) == D("35000")


def test_el_precio_efectivo_es_f_sobre_q_mas_v() -> None:
    tarifa = TarifaDosPartes(cargo_fijo=D("15000"), precio_variable=D("20"))
    assert tarifa.precio_efectivo(500) == D("50")
    assert tarifa.precio_efectivo(10000) == D("21.5")


def test_tarifa_con_cantidad_no_positiva_se_rechaza() -> None:
    tarifa = TarifaDosPartes(cargo_fijo=D("1"), precio_variable=D("1"))
    with pytest.raises(ValueError):
        tarifa.total(0)
    with pytest.raises(ValueError):
        tarifa.precio_efectivo(0)


def test_f_se_arma_con_atencion_y_stock() -> None:
    # 2 h x 1000 + 100 de embalaje + 200 de flete = 2300 de atención; 2300 + 400 de stock = 2700
    f = cargo_fijo_por_pedido(
        horas_de_atencion=D("2"),
        valor_de_la_hora=D("1000"),
        materiales_de_embalaje=D("100"),
        flete_no_cobrado=D("200"),
        costo_de_stock_por_pedido=D("400"),
    )
    assert f == D("2700")


@pytest.mark.parametrize(
    "faltante",
    [
        "horas_de_atencion",
        "valor_de_la_hora",
        "materiales_de_embalaje",
        "flete_no_cobrado",
        "costo_de_stock_por_pedido",
    ],
)
def test_sin_un_componente_no_hay_f(faltante: str) -> None:
    datos: dict[str, Decimal | None] = {
        "horas_de_atencion": D("1"),
        "valor_de_la_hora": D("1"),
        "materiales_de_embalaje": D("1"),
        "flete_no_cobrado": D("1"),
        "costo_de_stock_por_pedido": D("1"),
    }
    datos[faltante] = None
    assert cargo_fijo_por_pedido(**datos) is None


def test_un_componente_negativo_se_rechaza() -> None:
    with pytest.raises(ValueError):
        cargo_fijo_por_pedido(
            horas_de_atencion=D("1"),
            valor_de_la_hora=D("-1"),
            materiales_de_embalaje=D("0"),
            flete_no_cobrado=D("0"),
            costo_de_stock_por_pedido=D("0"),
        )


def test_el_techo_de_oportunidad_compara_f_con_la_perdida() -> None:
    assert (
        techo_de_oportunidad(
            cargo_fijo=D("3000"),
            margen_por_hora_cliente_grande=D("1000"),
            horas_desplazadas=D("2"),
        )
        is True
    )
    assert (
        techo_de_oportunidad(
            cargo_fijo=D("1000"),
            margen_por_hora_cliente_grande=D("1000"),
            horas_desplazadas=D("2"),
        )
        is False
    )
    assert (
        techo_de_oportunidad(
            cargo_fijo=None,
            margen_por_hora_cliente_grande=D("1000"),
            horas_desplazadas=D("2"),
        )
        is None
    )


def test_la_version_de_la_tarifa_es_la_huella_del_archivo() -> None:
    version = version_tarifa(b"f: 1\nv: 2\n", date(2026, 11, 29))
    assert version.startswith("tarifa-dos-partes;parametros=")
    assert version.endswith(";cargada=2026-11-29")
    assert "f: 1" not in version
    assert version != version_tarifa(b"f: 1\nv: 3\n", date(2026, 11, 29))
