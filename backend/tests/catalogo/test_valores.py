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
