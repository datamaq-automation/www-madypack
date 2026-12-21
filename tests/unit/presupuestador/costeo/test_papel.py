# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_papel.py
"""Papel por bolsa: casos de oro del dueño (SPEC 11) y costo con parámetros ficticios."""

from decimal import Decimal

import pytest
from src.domain.compartido.value_objects import FormatoBolsa
from src.domain.costeo.services import costo_papel, papel_comprado_g, peso_teorico_g, superficie_cm2

from tests.unit.catalogo.vigente import LIMITES


class ParametrosFalsos:
    """Números ficticios: no son precios ni calidad reales."""

    def __init__(self, solapa: str = "3") -> None:
        self._solapa = Decimal(solapa)

    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        return {"marron": Decimal(10), "blanco": Decimal(20)}[color]

    def calidad(self, bolsas: int) -> Decimal:
        return Decimal("0.4") if bolsas < 5000 else Decimal("0.5")

    def ancho_maximo_de_bobina_cm(self) -> Decimal:
        return Decimal(104)

    def solapa_cm(self) -> Decimal:
        return self._solapa


def _formato(ancho_mm: int, gramaje: int, color: str = "marron") -> FormatoBolsa:
    return FormatoBolsa.desde_mm(ancho_mm, 410, 120, gramaje, color)


@pytest.mark.parametrize(
    "ancho_mm,gramaje,bobina,gramos",
    [
        (300, 100, 88, "43.12"),
        (220, 100, 72, "35.28"),
        (280, 80, 83, "32.536"),
    ],
)
def test_casos_de_oro_de_peso(ancho_mm: int, gramaje: int, bobina: int, gramos: str) -> None:
    assert peso_teorico_g(_formato(ancho_mm, gramaje), Decimal(bobina)) == Decimal(gramos)


def test_superficie() -> None:
    assert superficie_cm2(_formato(300, 100), Decimal(88)) == Decimal(4312)


def test_papel_comprado_divide_por_q() -> None:
    assert papel_comprado_g(_formato(300, 100), Decimal(88), Decimal("0.5")) == Decimal("86.24")


@pytest.mark.parametrize("q", ["0", "-0.1", "1.1"])
def test_calidad_invalida(q: str) -> None:
    with pytest.raises(ValueError):
        papel_comprado_g(_formato(300, 100), Decimal(88), Decimal(q))


def test_costo_con_bobina_explicita_y_precio_por_color() -> None:
    # 43,12 g / 0,5 = 86,24 g; a 10 por kilo (marrón) y 20 (blanco)
    assert costo_papel(
        _formato(300, 100), ParametrosFalsos(), 5000, LIMITES, Decimal(88)
    ) == Decimal("0.8624")
    assert costo_papel(
        _formato(300, 100, "blanco"), ParametrosFalsos(), 5000, LIMITES, Decimal(88)
    ) == Decimal("1.7248")


def test_costo_sin_bobina_usa_la_solapa_por_defecto() -> None:
    # bobina = 60 + 24 + 3 = 87 -> 87 * 49 = 4263 cm² -> 42,63 g -> 85,26 g con Q 0,5
    assert costo_papel(_formato(300, 100), ParametrosFalsos(), 5000, LIMITES) == Decimal("0.8526")


def test_la_tirada_chica_tiene_peor_calidad_y_cuesta_mas_papel() -> None:
    chica = costo_papel(_formato(300, 100), ParametrosFalsos(), 1000, LIMITES, Decimal(88))
    # 43,12 g / 0,4 = 107,8 g a 10 por kilo
    assert chica == Decimal("1.078")
    assert chica > costo_papel(_formato(300, 100), ParametrosFalsos(), 5000, LIMITES, Decimal(88))
