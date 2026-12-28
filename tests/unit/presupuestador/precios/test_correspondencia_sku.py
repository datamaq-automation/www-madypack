# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_correspondencia_sku.py
"""Correspondencia combinación → SKU: 88 combinaciones, gramaje observado o 100."""

from itertools import product

import pytest
from src.domain.precios.services import (
    GRAMAJE_POR_DEFECTO,
    MODELO_POR_MEDIDA,
    gramaje_de_combinacion,
    sku_de_combinacion,
)
from src.domain.precios.value_objects import GRAMAJE_FIJADO, Sku

from tests.unit.catalogo.vigente import LOGOS, MANIJAS, MEDIDAS, PAPELES

COMBINACIONES = list(product(PAPELES, MEDIDAS, MANIJAS, LOGOS))


def test_hay_88_combinaciones_y_todas_tienen_modelo() -> None:
    assert len(COMBINACIONES) == 88
    assert set(MEDIDAS) == set(MODELO_POR_MEDIDA)


def test_el_por_defecto_es_100_y_el_80_observado_se_respeta() -> None:
    assert GRAMAJE_POR_DEFECTO == 100
    assert set(GRAMAJE_FIJADO.values()) <= {80, 100}


@pytest.mark.parametrize(("papel", "medida", "manija", "logo"), COMBINACIONES)
def test_cada_combinacion_tiene_gramaje_observado_o_100(
    papel: str, medida: str, manija: str, logo: str
) -> None:
    clave = (papel, medida, manija, logo)
    esperado = GRAMAJE_FIJADO.get(clave, 100)
    assert gramaje_de_combinacion(papel, medida, manija, logo) == esperado


@pytest.mark.parametrize(("papel", "medida", "manija", "logo"), COMBINACIONES)
def test_cada_combinacion_da_un_sku_valido_con_su_variante(
    papel: str, medida: str, manija: str, logo: str
) -> None:
    sku = Sku.desde_codigo(sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo))
    assert sku.con_manijas == (manija == "Con manija")
    assert sku.impresa == (logo == "Con logo")
    assert sku.gramaje == gramaje_de_combinacion(papel, medida, manija, logo)


def test_un_ejemplo_observado_y_uno_por_defecto() -> None:
    assert (
        sku_de_combinacion(
            papel="Kraft marrón", medida="12,5 x 8 x 19 cm", manija="Con manija", logo="Sin logo"
        )
        == "120819M100CML"
    )
    assert (
        sku_de_combinacion(
            papel="Kraft blanco", medida="16 x 10 x 24 cm", manija="Sin manija", logo="Con logo"
        )
        == "161024B100SMI"
    )


def test_una_medida_desconocida_falla() -> None:
    with pytest.raises(ValueError, match="medida"):
        sku_de_combinacion(
            papel="Kraft blanco", medida="9 x 9 x 9 cm", manija="Sin manija", logo="Sin logo"
        )
