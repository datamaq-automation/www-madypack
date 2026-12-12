# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ancho real por medida (hoja «medidas y pesos», 29/11/2026): las tres medidas «12» son 12,5 cm.

El texto del catálogo no cambia. Estos tests fijan el formato de máquina de las 10 medidas, para
que un cambio de tabla no mueva el costo sin que se note.
"""

from decimal import Decimal

import pytest

from domain.catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from domain.catalogo.valores import Combinacion, Medida
from presupuestador.costeo.application.costo_de_combinacion import (
    _ANCHO_REAL_MM,
    formato_de_combinacion,
)

MEDIDAS_12 = ("12,5 x 8 x 19 cm", "12,5 x 8 x 26 cm", "12,5 x 8 x 41 cm")


def _combinacion(medida: str) -> Combinacion:
    return Combinacion(PAPELES[0], MANIJAS[0], Medida(medida), LOGOS[0])


def test_la_tabla_cubre_exactamente_las_medidas_del_catalogo() -> None:
    assert set(_ANCHO_REAL_MM) == set(MEDIDAS)


@pytest.mark.parametrize("medida", MEDIDAS_12)
def test_las_medidas_12_tienen_ancho_real_de_125_mm(medida: str) -> None:
    formato = formato_de_combinacion(_combinacion(medida), gramaje=100)
    assert formato.ancho_cm == Decimal("12.5")


def test_el_formato_de_las_10_medidas_no_cambia_respecto_del_calculo_anterior() -> None:
    # Ancho = número del texto x 10 (coma decimal en 12,5); fuelle y alto, enteros x 10.
    for medida in MEDIDAS:
        ancho_texto, fuelle_texto, alto_texto = medida.removesuffix(" cm").split(" x ")
        formato = formato_de_combinacion(_combinacion(medida), gramaje=100)
        assert formato.ancho_cm * 10 == Decimal(ancho_texto.replace(",", ".")) * 10, medida
        assert formato.fuelle_cm * 10 == int(fuelle_texto) * 10, medida
        assert formato.alto_cm * 10 == int(alto_texto) * 10, medida


def test_el_texto_anterior_de_una_medida_12_se_lleva_al_actual() -> None:
    # Una cotización guardada con el texto viejo se costea igual que con el nuevo.
    from domain.catalogo.valores import Medida

    assert Medida("12 x 8 x 26 cm").texto == "12,5 x 8 x 26 cm"
    assert formato_de_combinacion(_combinacion("12 x 8 x 26 cm"), gramaje=100) == (
        formato_de_combinacion(_combinacion("12,5 x 8 x 26 cm"), gramaje=100)
    )


def test_una_medida_inexistente_sigue_rechazada() -> None:
    import pytest as _pytest

    from domain.catalogo.valores import Medida

    with _pytest.raises(ValueError):
        Medida("12 x 8 x 99 cm")
