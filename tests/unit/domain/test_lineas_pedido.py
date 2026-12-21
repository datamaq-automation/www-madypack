# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_lineas_pedido.py
"""Cotizacion.lineas_pedido: las bolsas como líneas del catálogo."""

import pytest
from src.domain.compartido.value_objects import Cantidad
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES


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

    assert linea.combinacion == CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[0])
    assert linea.cantidad == Cantidad(1500)


def test_una_bolsa_sin_opciones_no_tiene_combinacion() -> None:
    # El formulario deja las opciones optativas: una bolsa incompleta no tiene precio.
    incompleta = LineaBolsa("", MANIJAS[0], MEDIDAS[0], LOGOS[0], 1000)

    with pytest.raises(ValueError, match="fuera de catálogo"):
        _cotizacion(incompleta).lineas_pedido(CATALOGO)
