"""Ancho real por medida (hoja «medidas y pesos», 29/11/2026): las tres medidas «12» son 12,5 cm.

El texto del catálogo no cambia. Estos tests fijan el formato de máquina de las 10 medidas, para
que un cambio de tabla no mueva el costo sin que se note.
"""

from decimal import Decimal

import pytest

from catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from catalogo.valores import Combinacion, Medida
from presupuestador.costeo.aplicacion.costo_de_combinacion import (
    _ANCHO_REAL_MM,
    formato_de_combinacion,
)

MEDIDAS_12 = ("12 x 8 x 19 cm", "12 x 8 x 26 cm", "12 x 8 x 41 cm")


def _combinacion(medida: str) -> Combinacion:
    return Combinacion(PAPELES[0], MANIJAS[0], Medida(medida), LOGOS[0])


def test_la_tabla_cubre_exactamente_las_medidas_del_catalogo() -> None:
    assert set(_ANCHO_REAL_MM) == set(MEDIDAS)


@pytest.mark.parametrize("medida", MEDIDAS_12)
def test_las_medidas_12_tienen_ancho_real_de_125_mm(medida: str) -> None:
    formato = formato_de_combinacion(_combinacion(medida), gramaje=100)
    assert formato.ancho_cm == Decimal("12.5")


def test_el_formato_de_las_10_medidas_no_cambia_respecto_del_calculo_anterior() -> None:
    # Cálculo anterior: ancho = texto*10, con 120 mm pasado a 125 por el parche. Igual que la tabla.
    for medida in MEDIDAS:
        ancho, fuelle, alto = (int(x) * 10 for x in medida.removesuffix(" cm").split(" x "))
        ancho_anterior = {120: 125}.get(ancho, ancho)
        formato = formato_de_combinacion(_combinacion(medida), gramaje=100)
        assert formato.ancho_cm * 10 == ancho_anterior, medida
        assert formato.fuelle_cm * 10 == fuelle, medida
        assert formato.alto_cm * 10 == alto, medida
