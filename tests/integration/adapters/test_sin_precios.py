# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_sin_precios.py
"""Fuente de precios por defecto: siempre sin precio, así el valor queda null."""

from src.adapters.cotizaciones.gateways.precios.sin_precios import SinPreciosGateway
from src.domain.compartido.value_objects import Cantidad
from src.domain.cotizaciones.ports import FuentePreciosGateway

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES


def test_sin_precios_no_devuelve_precio_para_ninguna_combinacion() -> None:
    combinacion = CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[0])
    assert SinPreciosGateway().precio_unitario(combinacion, Cantidad(1000)) is None


def test_sin_precios_cumple_el_puerto_y_declara_su_origen() -> None:
    fuente: FuentePreciosGateway = SinPreciosGateway()
    assert fuente.origen == "sin-precios"
