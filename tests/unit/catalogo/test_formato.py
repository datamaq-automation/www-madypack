# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/catalogo/test_formato.py
"""Formato válido (SPEC 11): reglas confirmadas y funciones de cutoff y bobina."""

from decimal import Decimal
from typing import Any

import pytest
from src.domain.compartido.services import (
    ancho_de_bobina_cm,
    cutoff_cm,
    es_formato_valido,
    motivos_de_rechazo,
)
from src.domain.compartido.value_objects import FormatoBolsa

from tests.unit.catalogo.vigente import LIMITES


def _formato(
    ancho: int = 300, alto: int = 410, fuelle: int = 120, gramaje: int = 100, color: str = "marron"
) -> FormatoBolsa:
    return FormatoBolsa.desde_mm(ancho, alto, fuelle, gramaje, color)


def test_formato_tipico_es_valido() -> None:
    assert es_formato_valido(_formato(), LIMITES)
    assert motivos_de_rechazo(_formato(), LIMITES) == ()


@pytest.mark.parametrize("ancho", LIMITES.anchos_mm)
def test_los_seis_anchos_son_validos(ancho: int) -> None:
    assert es_formato_valido(_formato(ancho=ancho), LIMITES)


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("ancho", 130),
        ("fuelle", 70),
        ("fuelle", 190),
        ("alto", 0),
        ("alto", 500),
        ("gramaje", 90),
        ("color", "rojo"),
    ],
)
def test_formato_fuera_de_regla_se_rechaza(campo: str, valor: Any) -> None:
    assert not es_formato_valido(_formato(**{campo: valor}), LIMITES)


def test_limites_del_fuelle_y_del_cutoff_son_inclusivos() -> None:
    assert es_formato_valido(_formato(fuelle=80), LIMITES)
    assert es_formato_valido(_formato(fuelle=180, alto=410), LIMITES)
    # cutoff = 44 + 4 + 2 = 50 con fuelle 80; alto 470 mm da 53 exacto
    assert es_formato_valido(_formato(fuelle=80, alto=470), LIMITES)
    assert not es_formato_valido(_formato(fuelle=80, alto=471), LIMITES)


def test_cutoff() -> None:
    assert cutoff_cm(_formato()) == Decimal(49)


def test_ancho_de_bobina() -> None:
    assert ancho_de_bobina_cm(_formato(), Decimal(4), LIMITES) == Decimal(88)
    assert ancho_de_bobina_cm(_formato(ancho=220), Decimal(4), LIMITES) == Decimal(72)
    assert ancho_de_bobina_cm(_formato(ancho=280), Decimal(3), LIMITES) == Decimal(83)


@pytest.mark.parametrize("solapa", [Decimal("1.9"), Decimal("4.1")])
def test_solapa_fuera_de_2_a_4_cm_falla(solapa: Decimal) -> None:
    with pytest.raises(ValueError):
        ancho_de_bobina_cm(_formato(), solapa, LIMITES)
