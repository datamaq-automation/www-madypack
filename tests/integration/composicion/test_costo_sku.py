# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_costo_sku.py
"""Costo por SKU, precio neto con margen acotado, IVA solo en presentación. Valores sintéticos."""

from decimal import Decimal

import pytest
from src.infrastructure.composicion.costo_sku import (
    CostosDeBolsa,
    ParametrosDeMargen,
    con_iva,
    costo_de_descartable,
    costo_de_sku,
    precio_con_piso_de_contribucion,
    precio_de_sku,
    precio_neto,
    precios_por_sku,
)

from tests.unit.catalogo.vigente import CATALOGO

PAPEL = "Kraft marrón"
MEDIDA = "12,5 x 8 x 19 cm"
BASE = {(PAPEL, MEDIDA, 100): Decimal("10")}
MARGEN = ParametrosDeMargen(margen=Decimal("0.30"), piso=Decimal("0.10"), techo=Decimal("0.30"))


def _costos(**cambios: object) -> CostosDeBolsa:
    datos: dict[str, object] = {
        "base": BASE,
        "manijas": Decimal("3"),
        "impresion": Decimal("5"),
        "descartables": {"120819": Decimal("2")},
    }
    datos.update(cambios)
    return CostosDeBolsa(**datos)  # type: ignore[arg-type]


def test_la_variante_sin_manijas_ni_impresion_cuesta_solo_la_base() -> None:
    assert costo_de_sku(PAPEL, MEDIDA, "Sin manija", "Sin logo", _costos()) == Decimal("10")


def test_la_variante_con_manijas_e_impresion_suma_sus_costos() -> None:
    assert costo_de_sku(PAPEL, MEDIDA, "Con manija", "Con logo", _costos()) == Decimal("18")


def test_sin_costo_de_base_el_sku_queda_pendiente() -> None:
    assert costo_de_sku(PAPEL, MEDIDA, "Sin manija", "Sin logo", _costos(base={})) is None


def test_sin_costo_de_manijas_la_variante_con_manijas_queda_pendiente() -> None:
    assert costo_de_sku(PAPEL, MEDIDA, "Con manija", "Sin logo", _costos(manijas=None)) is None


def test_un_descartable_sin_costo_es_pendiente_y_no_cero() -> None:
    assert costo_de_descartable("120819", _costos()) == Decimal("2")
    assert costo_de_descartable("999999", _costos()) is None


def test_el_precio_neto_es_costo_por_uno_mas_margen() -> None:
    assert precio_neto(Decimal("10"), MARGEN) == Decimal("13.00")


def test_el_margen_se_acota_por_el_piso() -> None:
    bajo = ParametrosDeMargen(Decimal("0.01"), Decimal("0.10"), Decimal("0.30"))
    assert precio_neto(Decimal("10"), bajo) == Decimal("11.00")


def test_el_redondeo_es_configurable() -> None:
    p = ParametrosDeMargen(Decimal("0.25"), Decimal("0"), Decimal("0.30"), decimales=0)
    assert precio_neto(Decimal("10"), p) == Decimal("13")


def test_el_iva_solo_se_aplica_en_la_presentacion() -> None:
    assert con_iva(Decimal("13.00"), Decimal("0.21")) == Decimal("15.73")


def test_sin_costo_o_sin_margen_el_precio_es_pendiente_y_no_cero() -> None:
    assert precio_de_sku(None, MARGEN) is None
    assert precio_de_sku(Decimal("10"), None) is None


def test_un_piso_mayor_que_el_techo_se_rechaza() -> None:
    with pytest.raises(ValueError):
        ParametrosDeMargen(Decimal("0.2"), Decimal("0.2"), Decimal("0.1"))


def test_la_lista_tiene_las_88_combinaciones_y_todas_pendientes_sin_costos() -> None:
    precios = precios_por_sku(
        CostosDeBolsa(base={}, manijas=None, impresion=None, descartables={}),
        parametros=None,
        catalogo=CATALOGO,
    )
    assert len(precios) == 88
    assert all(valor is None for valor in precios.values())


def test_con_costos_y_margen_la_lista_calcula_precios() -> None:
    costos = _costos(base={(PAPEL, MEDIDA, 100): Decimal("10")})
    precios = precios_por_sku(costos, MARGEN, CATALOGO)
    assert precios["120819M100SML"] == Decimal("13.00")
    assert precios["120819M100CMI"] == Decimal("23.40")
    assert sum(1 for v in precios.values() if v is None) > 0


def test_el_margen_en_cero_y_en_treinta_por_ciento_son_validos() -> None:
    cero = ParametrosDeMargen(Decimal("0"), Decimal("0"), Decimal("0"))
    treinta = ParametrosDeMargen(Decimal("0.30"), Decimal("0"), Decimal("0.30"))
    assert precio_neto(Decimal("10"), cero) == Decimal("10.00")
    assert precio_neto(Decimal("10"), treinta) == Decimal("13.00")


def test_un_margen_fuera_del_rango_de_cero_a_treinta_falla_con_mensaje_claro() -> None:
    with pytest.raises(ValueError, match="entre 0 % y 30 %"):
        ParametrosDeMargen(Decimal("0.31"), Decimal("0"), Decimal("0.30"))
    with pytest.raises(ValueError, match="entre 0 % y 30 %"):
        ParametrosDeMargen(Decimal("-0.01"), Decimal("0"), Decimal("0.30"))


def test_el_piso_de_contribucion_no_deja_el_precio_bajo_el_costo_variable() -> None:
    assert precio_con_piso_de_contribucion(Decimal("9"), Decimal("10")) == Decimal("10")
    assert precio_con_piso_de_contribucion(Decimal("13"), Decimal("10")) == Decimal("13")


def test_el_piso_de_contribucion_se_aplica_en_el_precio_del_sku_con_margen_cero() -> None:
    cero = ParametrosDeMargen(Decimal("0"), Decimal("0"), Decimal("0.30"))
    # Costo completo 10, costo variable 11 (sintético): sin piso, el precio sería 10.
    assert precio_de_sku(Decimal("10"), cero, costo_variable=Decimal("11")) == Decimal("11")


def test_el_piso_de_contribucion_se_aplica_con_margen_treinta() -> None:
    treinta = ParametrosDeMargen(Decimal("0.30"), Decimal("0"), Decimal("0.30"))
    # Costo completo 10 con 30 % = 13; costo variable 8: el piso no cambia el precio.
    assert precio_de_sku(Decimal("10"), treinta, costo_variable=Decimal("8")) == Decimal("13.00")
    # Costo variable 15 (sintético): el piso sube el precio a 15.
    assert precio_de_sku(Decimal("10"), treinta, costo_variable=Decimal("15")) == Decimal("15")


def test_sin_costo_variable_el_piso_no_se_aplica_y_sin_costo_sigue_pendiente() -> None:
    treinta = ParametrosDeMargen(Decimal("0.30"), Decimal("0"), Decimal("0.30"))
    assert precio_de_sku(Decimal("10"), treinta) == Decimal("13.00")
    assert precio_de_sku(None, treinta, costo_variable=Decimal("8")) is None
