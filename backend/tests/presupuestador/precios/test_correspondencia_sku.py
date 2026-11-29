"""Correspondencia combinación pública → SKU: 88 combinaciones, gramaje pendiente si falta."""

from itertools import product

import pytest

from catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from presupuestador.precios.dominio.correspondencia_sku import (
    MODELO_POR_MEDIDA,
    sku_de_combinacion,
)
from presupuestador.precios.dominio.sku import Sku

COMBINACIONES = list(product(PAPELES, MEDIDAS, MANIJAS, LOGOS))


def test_hay_88_combinaciones_y_todas_tienen_modelo() -> None:
    assert len(COMBINACIONES) == 88
    assert set(MEDIDAS) == set(MODELO_POR_MEDIDA)


@pytest.mark.parametrize(("papel", "medida", "manija", "logo"), COMBINACIONES)
def test_sin_gramaje_el_sku_queda_pendiente(
    papel: str, medida: str, manija: str, logo: str
) -> None:
    assert (
        sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo, gramaje=None)
        is None
    )


@pytest.mark.parametrize(("papel", "medida", "manija", "logo"), COMBINACIONES)
def test_con_gramaje_el_sku_se_parsea_con_su_variante(
    papel: str, medida: str, manija: str, logo: str
) -> None:
    codigo = sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo, gramaje=100)
    assert codigo is not None
    sku = Sku.desde_codigo(codigo)
    assert sku.con_manijas == (manija == "Con manija")
    assert sku.impresa == (logo == "Con logo")


def test_un_ejemplo_concreto() -> None:
    codigo = sku_de_combinacion(
        papel="Kraft marrón",
        medida="12,5 x 8 x 19 cm",
        manija="Con manija",
        logo="Sin logo",
        gramaje=100,
    )
    assert codigo == "120819M100CML"


def test_un_gramaje_fuera_de_80_y_100_falla() -> None:
    with pytest.raises(ValueError, match="gramaje"):
        sku_de_combinacion(
            papel="Kraft blanco",
            medida="16 x 10 x 24 cm",
            manija="Sin manija",
            logo="Sin logo",
            gramaje=90,
        )
