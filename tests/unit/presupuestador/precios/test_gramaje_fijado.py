# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_gramaje_fijado.py
"""Gramaje fijado: 51 combinaciones del catálogo, con 80 o 100 g."""

from itertools import product

from src.domain.precios.value_objects import GRAMAJE_FIJADO

from tests.unit.catalogo.vigente import LOGOS, MANIJAS, MEDIDAS, PAPELES

TODAS = set(product(PAPELES, MEDIDAS, MANIJAS, LOGOS))


def test_hay_51_combinaciones_fijadas() -> None:
    assert len(GRAMAJE_FIJADO) == 51


def test_todas_son_combinaciones_del_catalogo() -> None:
    assert set(GRAMAJE_FIJADO) <= TODAS


def test_los_gramajes_son_80_o_100() -> None:
    assert set(GRAMAJE_FIJADO.values()) <= {80, 100}
