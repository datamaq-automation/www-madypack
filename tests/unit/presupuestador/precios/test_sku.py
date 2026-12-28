# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_sku.py
"""SKU propio: parseo, gramaje en la identidad y errores. Son códigos de producto."""

import pytest
from src.domain.precios.exceptions import SkuInvalido
from src.domain.precios.value_objects import Sku

# Los 28 códigos de la hoja STOCK, tal como los entregó xubio-api (solo códigos de producto).
SKUS_STOCK = [
    "120819B080SML",
    "120819M100SML",
    "120826B080SML",
    "120826M100SML",
    "120841B080SML",
    "120841M100SML",
    "161024M100SML",
    "221020M100SML",
    "221030B100SML",
    "221030M100SML",
    "221041B100SML",
    "221041M100SML",
    "221230M100SML",
    "221241M100SML",
    "261236B100SML",
    "261236M100SML",
    "261241M100SML",
    "281236M100SML",
    "281241M080SML",
    "281638B100SML",
    "281638M080SML",
    "281638M100SML",
    "301232B100SML",
    "301232M100SML",
    "301241B100SML",
    "301241M080SML",
    "301241M100SML",
    "301643M100SML",
]


def test_la_lista_de_stock_tiene_28_skus() -> None:
    assert len(SKUS_STOCK) == 28 and len(set(SKUS_STOCK)) == 28


def test_el_gramaje_es_parte_de_la_identidad() -> None:
    a = Sku.desde_codigo("301241M080SML")
    b = Sku.desde_codigo("301241M100SML")
    assert (a.modelo, a.papel) == (b.modelo, b.papel)
    assert a.gramaje == 80 and b.gramaje == 100
    assert a != b


def test_cada_codigo_de_stock_se_parsea() -> None:
    for codigo in SKUS_STOCK:
        sku = Sku.desde_codigo(codigo)
        assert sku.sufijo == "SML" and sku.gramaje in (80, 100)


def test_el_papel_se_traduce_a_su_nombre() -> None:
    assert Sku.desde_codigo("120819M100SML").papel == "Kraft marrón"
    assert Sku.desde_codigo("120819B080SML").papel == "Kraft blanco"


@pytest.mark.parametrize(
    "codigo",
    ["120819X100SML", "120819M090SML", "12081M100SML", "120819M100XYZ", "BOLSA-001", ""],
)
def test_un_codigo_mal_formado_o_con_sufijo_desconocido_falla(codigo: str) -> None:
    with pytest.raises(SkuInvalido):
        Sku.desde_codigo(codigo)


@pytest.mark.parametrize(
    ("codigo", "con_manijas", "impresa"),
    [
        ("120819M100SML", False, False),
        ("120819M100CML", True, False),
        ("120819M100SMI", False, True),
        ("120819M100CMI", True, True),
    ],
)
def test_las_cuatro_variantes_se_parsean_con_manijas_e_impresion(
    codigo: str, con_manijas: bool, impresa: bool
) -> None:
    sku = Sku.desde_codigo(codigo)
    assert (sku.con_manijas, sku.impresa) == (con_manijas, impresa)


@pytest.mark.parametrize("codigo", ["120819M100XML", "120819M100SMX", "120819M100SS1"])
def test_un_sufijo_fuera_de_las_variantes_confirmadas_falla(codigo: str) -> None:
    with pytest.raises(SkuInvalido):
        Sku.desde_codigo(codigo)
