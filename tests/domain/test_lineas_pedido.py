# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cotizacion.lineas_pedido: las bolsas como líneas del catálogo."""

import pytest

from domain.catalogo.value_objects import (
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    Cantidad,
    Combinacion,
    Medida,
)
from domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from tests.catalogo.vigente import CATALOGO


def _cotizacion(*bolsas: LineaBolsa) -> Cotizacion:
    return Cotizacion(
        nombre="Ana Ficticia",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        bolsas=bolsas,
        comentarios="",
        acepta_promociones=False,
    )


def test_convierte_cada_bolsa_en_una_linea_del_catalogo() -> None:
    bolsa = LineaBolsa(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[0], 1500)

    (linea,) = _cotizacion(bolsa).lineas_pedido(CATALOGO)

    assert linea.combinacion == Combinacion(PAPELES[0], MANIJAS[0], Medida(MEDIDAS[0]), LOGOS[0])
    assert linea.cantidad == Cantidad(1500)


def test_una_bolsa_sin_opciones_no_tiene_combinacion() -> None:
    # El formulario deja las opciones optativas: una bolsa incompleta no tiene precio.
    incompleta = LineaBolsa("", MANIJAS[0], MEDIDAS[0], LOGOS[0], 1000)

    with pytest.raises(ValueError, match="fuera de catálogo"):
        _cotizacion(incompleta).lineas_pedido(CATALOGO)
