# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/remuneraciones/test_convenio_mas_porcentaje.py
"""ConvenioMasPorcentaje: piso, techo y pendiente. Valores de ejemplo, NO son reales."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.remuneraciones.services import ConvenioMasPorcentaje, PoliticaConvenio
from src.domain.remuneraciones.value_objects import BaseHoraria, Categoria, EscalaSalarial

# Ejemplo (ficticio): escala de prueba de 1 000 000 mensual para la categoría 1.
ESCALA = EscalaSalarial(desde=date(2026, 10, 1), mensuales={1: Decimal("1000000")})
CAT1 = Categoria(1)
B184 = BaseHoraria(184)
CONVENIO = PoliticaConvenio([ESCALA])
FECHA = date(2026, 11, 1)


def test_sin_porcentaje_definido_el_costo_es_pendiente() -> None:
    assert ConvenioMasPorcentaje(CONVENIO, None, Decimal("0.5")).costo(CAT1, B184, FECHA) is None


def test_el_porcentaje_supera_el_convenio() -> None:
    # Ejemplo: 10 % sobre 1 000 000 = 1 100 000 mensual.
    costo = ConvenioMasPorcentaje(CONVENIO, Decimal("0.10"), Decimal("0.5")).costo(
        CAT1, B184, FECHA
    )
    assert costo is not None
    assert costo.mensual == Decimal("1100000.00")
    assert costo.hora == Decimal("5978.26")
    assert costo.politica == "convenio-mas-porcentaje"


def test_cero_por_ciento_es_el_convenio_exacto() -> None:
    costo = ConvenioMasPorcentaje(CONVENIO, Decimal("0"), Decimal("0.5")).costo(CAT1, B184, FECHA)
    assert costo is not None and costo.mensual == Decimal("1000000.00")


def test_un_porcentaje_negativo_no_se_admite_por_debajo_del_convenio() -> None:
    with pytest.raises(ValueError):
        ConvenioMasPorcentaje(CONVENIO, Decimal("-0.01"), Decimal("0.5"))


def test_un_porcentaje_sobre_el_techo_es_error_y_no_se_recorta() -> None:
    with pytest.raises(ValueError):
        ConvenioMasPorcentaje(CONVENIO, Decimal("0.9"), Decimal("0.5"))


def test_sin_escala_vigente_no_hay_costo() -> None:
    politica = ConvenioMasPorcentaje(CONVENIO, Decimal("0.10"), Decimal("0.5"))
    assert politica.costo(CAT1, B184, date(2026, 9, 1)) is None


def test_el_techo_no_puede_ser_negativo() -> None:
    with pytest.raises(ValueError):
        ConvenioMasPorcentaje(CONVENIO, None, Decimal("-1"))
