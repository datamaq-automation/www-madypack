# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_estimar_valor.py
"""Estimación del valor por canal (SPEC 09), con una fuente de precios falsa."""

import logging
from decimal import Decimal

import pytest
from src.adapters.cotizaciones.gateways.estrategia_formulario import EstrategiaFormularioGateway
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.cotizaciones.entities import CANAL_FORMULARIO
from src.domain.cotizaciones.exceptions import CanalSinEstrategia
from src.domain.cotizaciones.value_objects import LineaPedido

from tests.unit.application.fakes import PreciosFalsos
from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES


def _combinacion(i: int = 0) -> Combinacion:
    return CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[i], LOGOS[0])


def _estimador(precios: PreciosFalsos) -> EstimarValorConversionUseCase:
    return EstimarValorConversionUseCase({CANAL_FORMULARIO: EstrategiaFormularioGateway()}, precios)


def test_suma_cantidad_por_precio_unitario() -> None:
    precios = PreciosFalsos({_combinacion(0): Decimal("100"), _combinacion(1): Decimal("50")})
    lineas = [
        LineaPedido(_combinacion(0), Cantidad(2000)),
        LineaPedido(_combinacion(1), Cantidad(1000)),
    ]

    valor = _estimador(precios).execute(CANAL_FORMULARIO, lineas)

    assert valor is not None
    assert valor.monto == Decimal("250000")
    assert valor.canal == CANAL_FORMULARIO
    assert valor.origen == "falso"


def test_falta_el_precio_de_una_linea_devuelve_none_y_registra_cual(
    caplog: pytest.LogCaptureFixture,
) -> None:
    precios = PreciosFalsos({_combinacion(0): Decimal("100")})
    lineas = [
        LineaPedido(_combinacion(0), Cantidad(1000)),
        LineaPedido(_combinacion(1), Cantidad(1000)),
    ]

    with caplog.at_level(logging.WARNING):
        valor = _estimador(precios).execute(CANAL_FORMULARIO, lineas)

    assert valor is None
    assert "sin precio para 1 línea" in caplog.text
    assert repr(_combinacion(1)) in caplog.text


def test_cantidad_cero_no_cuenta_ni_pide_precio() -> None:
    precios = PreciosFalsos({})  # ninguna combinación tiene precio
    lineas = [LineaPedido(_combinacion(0), Cantidad(0))]

    valor = _estimador(precios).execute(CANAL_FORMULARIO, lineas)

    assert valor is not None
    assert valor.monto == Decimal("0")
    assert precios.consultas == []


def test_redondea_el_total_a_la_centena() -> None:
    precios = PreciosFalsos({_combinacion(0): Decimal("1234.5")})

    valor = _estimador(precios).execute(
        CANAL_FORMULARIO, [LineaPedido(_combinacion(0), Cantidad(1))]
    )

    assert valor is not None
    assert valor.monto == Decimal("1200")


def test_consulta_el_precio_con_combinacion_y_cantidad() -> None:
    precios = PreciosFalsos({_combinacion(0): Decimal("10")})

    _estimador(precios).execute(CANAL_FORMULARIO, [LineaPedido(_combinacion(0), Cantidad(3000))])

    assert precios.consultas == [(_combinacion(0), 3000)]


def test_canal_inexistente_falla() -> None:
    with pytest.raises(CanalSinEstrategia):
        _estimador(PreciosFalsos({})).execute("whatsapp", [])
