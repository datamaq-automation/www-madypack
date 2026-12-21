# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_costeador.py
"""Costeador con parámetros ficticios: ningún monto real."""

from decimal import Decimal

import pytest
from src.domain.compartido.value_objects import FormatoBolsa
from src.domain.costeo.services import Costeador, redondear_dinero

from tests.unit.catalogo.vigente import LIMITES


class ParametrosFalsos:
    def __init__(self, bobina_maxima: str = "104") -> None:
        self._bobina_maxima = Decimal(bobina_maxima)

    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        return Decimal(10)

    def calidad(self, bolsas: int) -> Decimal:
        return Decimal("0.5")

    def solapa_cm(self) -> Decimal:
        return Decimal(4)

    def ancho_maximo_de_bobina_cm(self) -> Decimal:
        return self._bobina_maxima

    def costo_hora_variable(self, maquina: str) -> Decimal:
        return Decimal(100)

    def costo_hora_fijo(self, maquina: str) -> Decimal:
        return Decimal(300)

    def velocidad_ideal_por_hora(self, maquina: str) -> Decimal:
        return Decimal(1000)

    def disponibilidad(self, maquina: str) -> Decimal:
        return Decimal("0.8")

    def performance(self, maquina: str) -> Decimal:
        return Decimal("0.5")

    def horas_de_preparacion(self, maquina: str) -> Decimal:
        return Decimal(1)

    def cobertura_g_m2(self, aplicacion: str) -> Decimal:
        return Decimal(10)

    def precio_del_kilo_de_pegamento(self, aplicacion: str) -> Decimal:
        return Decimal(2)


def _formato(ancho_mm: int = 300, alto_mm: int = 410) -> FormatoBolsa:
    return FormatoBolsa.desde_mm(ancho_mm, alto_mm, 120, 100, "marron")


def test_costo_variable_suma_papel_pegamento_y_mano_de_obra_variable() -> None:
    costo = Costeador(ParametrosFalsos(), LIMITES).costear(_formato(), "m1", 1000)
    # papel: 43,12 g / 0,5 = 86,24 g a 10/kg
    assert costo.papel == Decimal("0.8624")
    assert costo.mano_de_obra_variable == Decimal("0.6000")
    assert costo.costo_variable == costo.papel + costo.pegamento + costo.mano_de_obra_variable


def test_costo_estandar_agrega_la_mano_de_obra_fija_fuera_del_piso() -> None:
    costo = Costeador(ParametrosFalsos(), LIMITES).costear(_formato(), "m1", 1000)
    assert costo.mano_de_obra_fija_absorbida == Decimal("1.8000")
    assert costo.costo_estandar == costo.costo_variable + costo.mano_de_obra_fija_absorbida
    assert costo.costo_variable < costo.costo_estandar


def test_formato_invalido_no_se_costea() -> None:
    with pytest.raises(ValueError, match="no presupuestable"):
        Costeador(ParametrosFalsos(), LIMITES).costear(_formato(ancho_mm=130), "m1", 1000)


def test_bobina_mayor_al_maximo_no_se_costea() -> None:
    with pytest.raises(ValueError, match="bobina"):
        Costeador(ParametrosFalsos(bobina_maxima="80"), LIMITES).costear(_formato(), "m1", 1000)


def test_redondeo_mitad_hacia_arriba_a_cuatro_decimales() -> None:
    assert redondear_dinero(Decimal("0.12345")) == Decimal("0.1235")
    assert redondear_dinero(Decimal("0.12344")) == Decimal("0.1234")
