# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del catálogo: medida, cantidad y combinación."""

import pytest

from domain.catalogo.services import todas_las_combinaciones
from domain.catalogo.value_objects import (
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    Cantidad,
    Combinacion,
    Medida,
)
from tests.catalogo.vigente import CATALOGO


def test_medida_acepta_las_del_catalogo() -> None:
    assert Medida(MEDIDAS[0]).texto == MEDIDAS[0]


def test_medida_fuera_de_catalogo_falla() -> None:
    with pytest.raises(ValueError, match="medida fuera de catálogo"):
        Medida("1 x 1 x 1 cm")


def test_cantidad_cero_es_valida() -> None:
    assert Cantidad(0).unidades == 0


def test_cantidad_negativa_falla() -> None:
    with pytest.raises(ValueError, match="cantidad fuera de rango"):
        Cantidad(-1)


def test_cantidad_por_encima_del_tope_falla() -> None:
    with pytest.raises(ValueError, match="cantidad fuera de rango"):
        Cantidad(10_000_001)


def test_combinacion_valida() -> None:
    c = Combinacion(PAPELES[0], MANIJAS[0], Medida(MEDIDAS[0]), LOGOS[0])
    assert c.papel == PAPELES[0]


@pytest.mark.parametrize(
    ("papel", "manija", "logo"),
    [
        ("Papel inventado", MANIJAS[0], LOGOS[0]),
        (PAPELES[0], "Manija inventada", LOGOS[0]),
        (PAPELES[0], MANIJAS[0], "Logo inventado"),
    ],
)
def test_combinacion_con_opcion_fuera_de_catalogo_falla(papel: str, manija: str, logo: str) -> None:
    with pytest.raises(ValueError, match="fuera de catálogo"):
        Combinacion(papel, manija, Medida(MEDIDAS[0]), logo)


def test_hay_80_combinaciones_distintas_y_validas() -> None:
    combinaciones = list(todas_las_combinaciones())
    assert len(combinaciones) == 88
    assert len(set(combinaciones)) == 88


def test_el_catalogo_lleva_un_texto_anterior_a_la_medida_vigente() -> None:
    """Las cotizaciones guardadas antes del 29/11/2026 traen las medidas «12»."""
    for anterior, vigente in CATALOGO.textos_anteriores.items():
        assert CATALOGO.medida(anterior) == Medida(vigente)
        assert anterior not in CATALOGO.medidas


@pytest.mark.parametrize(
    ("papel", "manija", "medida", "logo"),
    [
        ("otro", "Con manija", "16 x 10 x 24 cm", "Con logo"),
        ("Kraft marrón", "otra", "16 x 10 x 24 cm", "Con logo"),
        ("Kraft marrón", "Con manija", "1 x 1 x 1 cm", "Con logo"),
        ("Kraft marrón", "Con manija", "16 x 10 x 24 cm", "otro"),
        ("", "Con manija", "16 x 10 x 24 cm", "Con logo"),
    ],
)
def test_el_catalogo_rechaza_lo_que_no_es_una_opcion(
    papel: str, manija: str, medida: str, logo: str
) -> None:
    with pytest.raises(ValueError, match="fuera de catálogo"):
        CATALOGO.combinacion(papel, manija, medida, logo)


def test_las_combinaciones_del_catalogo_son_las_de_antes() -> None:
    assert list(CATALOGO.combinaciones()) == list(todas_las_combinaciones())
