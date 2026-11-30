"""Costo por SKU y descartable: pendiente sin dato, base más variante. Datos ficticios."""

from decimal import Decimal

import pytest

from composicion.costo_sku import (
    CostosDeBolsa,
    costo_de_descartable,
    costo_de_sku,
    precio_de_sku,
)

PAPEL = "Kraft marrón"
MEDIDA = "12,5 x 8 x 19 cm"
BASE = {(PAPEL, MEDIDA, 100): Decimal("10")}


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


def test_un_costo_que_la_variante_no_lleva_no_deja_pendiente() -> None:
    assert costo_de_sku(PAPEL, MEDIDA, "Sin manija", "Sin logo", _costos(manijas=None)) == Decimal(
        "10"
    )


def test_un_descartable_sin_costo_es_pendiente_y_no_cero() -> None:
    assert costo_de_descartable("120819", _costos()) == Decimal("2")
    assert costo_de_descartable("999999", _costos()) is None


def test_el_precio_queda_pendiente_sin_costo_o_sin_margen() -> None:
    assert precio_de_sku(None, Decimal("0.3")) is None
    assert precio_de_sku(Decimal("10"), None) is None


def test_el_precio_con_costo_y_margen_no_tiene_formula_todavia() -> None:
    with pytest.raises(NotImplementedError):
        precio_de_sku(Decimal("10"), Decimal("0.3"))


def test_la_lista_tiene_las_88_combinaciones_y_todas_pendientes_sin_costos() -> None:
    from composicion.costo_sku import precios_por_sku

    precios = precios_por_sku(
        CostosDeBolsa(base={}, manijas=None, impresion=None, descartables={}), margen=None
    )
    assert len(precios) == 88
    assert all(valor is None for valor in precios.values())


def test_con_margen_y_costos_falla_hasta_fijar_la_formula() -> None:
    import pytest as _pytest

    from composicion.costo_sku import precios_por_sku

    costos = CostosDeBolsa(
        base={("Kraft marrón", "12,5 x 8 x 19 cm", 100): Decimal("10")},
        manijas=Decimal("3"),
        impresion=Decimal("5"),
        descartables={},
    )
    with _pytest.raises(NotImplementedError):
        precios_por_sku(costos, margen=Decimal("0.3"))
