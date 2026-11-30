"""Formato de intercambio v2 (SKU): códigos válidos, v1 como historial, hash igual. Ficticios."""

from datetime import date
from decimal import Decimal

import pytest

from presupuestador.precios.dominio.intercambio import (
    DatosDeLista,
    ListaInvalida,
    codigo_valido,
    construir_lista_intercambio,
    hash_de_precios,
)

LISTA = DatosDeLista(9101, "Lista 2026-12 (ejemplo)", date(2026, 12, 1), None, Decimal("21"))


def _construir(precios: dict[str, Decimal | None], version: int = 2):  # type: ignore[no-untyped-def]
    return construir_lista_intercambio(
        lista=LISTA,
        precios=precios,
        version_politica="p",
        version_capacidad="c",
        generador="www-madypack",
        version_generador="ejemplo",
        fecha=date(2026, 12, 1),
        version=version,
    )


def test_v2_es_la_version_por_defecto_y_usa_el_sku() -> None:
    doc = _construir({"120819M100SML": Decimal("100")}).documento
    assert doc["version_formato"] == 2
    assert doc["precios"] == [{"codigo": "120819M100SML", "precio": "100.00"}]


@pytest.mark.parametrize(
    "codigo", ["120819M100SML", "301643M100SML", "CARGO-001", "DESC-120819", "DESC-MOD-A1"]
)
def test_v2_acepta_sku_cargo_y_descartables(codigo: str) -> None:
    assert codigo_valido(codigo, 2)


@pytest.mark.parametrize("codigo", ["120819X100SML", "120819M090SML", "BOLSA-001", "DESC-ab_c"])
def test_v2_rechaza_codigos_mal_formados(codigo: str) -> None:
    assert not codigo_valido(codigo, 2)


def test_v1_sigue_disponible_como_historial() -> None:
    doc = _construir({"BOLSA-001": Decimal("100")}, version=1).documento
    assert doc["version_formato"] == 1


def test_un_sku_en_v1_se_rechaza() -> None:
    with pytest.raises(ListaInvalida):
        _construir({"120819M100SML": Decimal("100")}, version=1)


def test_una_version_desconocida_se_rechaza() -> None:
    with pytest.raises(ListaInvalida, match="versión"):
        _construir({}, version=9)


def test_el_hash_de_v2_usa_el_mismo_algoritmo() -> None:
    items = [
        {"codigo": "120819M100SML", "precio": "100.00"},
        {"codigo": "CARGO-001", "precio": "50.00"},
    ]
    doc = _construir({"120819M100SML": Decimal("100"), "CARGO-001": Decimal("50")}).documento
    assert doc["hash"] == hash_de_precios(items)
