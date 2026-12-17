# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fuente de precios por defecto: siempre sin precio, así el valor queda null."""

from adapters.cotizaciones.gateways.precios.sin_precios import SinPreciosGateway
from domain.catalogo.value_objects import (
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    Cantidad,
    Combinacion,
    Medida,
)
from domain.cotizaciones.ports import FuentePreciosGateway


def test_sin_precios_no_devuelve_precio_para_ninguna_combinacion() -> None:
    combinacion = Combinacion(PAPELES[0], MANIJAS[0], Medida(MEDIDAS[0]), LOGOS[0])
    assert SinPreciosGateway().precio_unitario(combinacion, Cantidad(1000)) is None


def test_sin_precios_cumple_el_puerto_y_declara_su_origen() -> None:
    fuente: FuentePreciosGateway = SinPreciosGateway()
    assert fuente.origen == "sin-precios"
