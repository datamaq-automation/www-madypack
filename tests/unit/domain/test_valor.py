# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_valor.py
"""Valor estimado: redondeo a la centena y validaciones del objeto de valor."""

from decimal import Decimal

import pytest
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.cotizaciones.services import redondear_a_centena
from src.domain.cotizaciones.value_objects import LineaPedido, ValorEstimado

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES


def _combinacion() -> Combinacion:
    return CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[0])


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        (Decimal("0"), Decimal("0")),
        (Decimal("1"), Decimal("0")),
        (Decimal("1249"), Decimal("1200")),
        (Decimal("1250"), Decimal("1300")),
        (Decimal("1234.5"), Decimal("1200")),
        (Decimal("250000"), Decimal("250000")),
    ],
)
def test_redondeo_a_la_centena(entrada: Decimal, esperado: Decimal) -> None:
    assert redondear_a_centena(entrada) == esperado


def test_linea_con_cantidad_cero_es_valida() -> None:
    linea = LineaPedido(_combinacion(), Cantidad(0))
    assert linea.cantidad.unidades == 0


def test_valor_estimado_guarda_monto_canal_y_origen() -> None:
    valor = ValorEstimado(monto=Decimal("1200"), canal="formulario", origen="falso")
    assert (valor.monto, valor.canal, valor.origen) == (Decimal("1200"), "formulario", "falso")


def test_valor_estimado_negativo_falla() -> None:
    with pytest.raises(ValueError, match="no puede ser negativo"):
        ValorEstimado(monto=Decimal("-1"), canal="formulario", origen="falso")
