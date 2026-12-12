# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fuente de precios por defecto: siempre sin precio, así el valor queda null."""

from adapters.cotizaciones.precios.sin_precios import SinPrecios
from application.cotizaciones.puertos import FuentePrecios
from domain.catalogo.valores import Cantidad, Combinacion, Medida
from domain.catalogo.value_objects import LOGOS, MANIJAS, MEDIDAS, PAPELES


def test_sin_precios_no_devuelve_precio_para_ninguna_combinacion() -> None:
    combinacion = Combinacion(PAPELES[0], MANIJAS[0], Medida(MEDIDAS[0]), LOGOS[0])
    assert SinPrecios().precio_unitario(combinacion, Cantidad(1000)) is None


def test_sin_precios_cumple_el_puerto_y_declara_su_origen() -> None:
    fuente: FuentePrecios = SinPrecios()
    assert fuente.origen == "sin-precios"
