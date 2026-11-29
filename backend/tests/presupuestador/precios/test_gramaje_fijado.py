"""Gramaje fijado: 51 combinaciones del catálogo, con 80 o 100 g."""

from itertools import product

from catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from presupuestador.precios.dominio.gramaje_fijado import GRAMAJE_FIJADO

TODAS = set(product(PAPELES, MEDIDAS, MANIJAS, LOGOS))


def test_hay_51_combinaciones_fijadas() -> None:
    assert len(GRAMAJE_FIJADO) == 51


def test_todas_son_combinaciones_del_catalogo() -> None:
    assert set(GRAMAJE_FIJADO) <= TODAS


def test_los_gramajes_son_80_o_100() -> None:
    assert set(GRAMAJE_FIJADO.values()) <= {80, 100}
