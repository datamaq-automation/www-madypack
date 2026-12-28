# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_mano_de_obra.py
"""Mano de obra por bolsa buena con parámetros ficticios (ningún valor real)."""

from decimal import Decimal

import pytest
from src.domain.costeo.services import (
    bolsas_buenas_por_hora,
    mano_de_obra_fija_absorbida,
    mano_de_obra_variable,
)


class MaquinaFalsa:
    """Una máquina ficticia que implementa los dos puertos."""

    def __init__(self, disponibilidad: str = "0.8") -> None:
        self._a = Decimal(disponibilidad)

    def costo_hora_variable(self, maquina: str) -> Decimal:
        return Decimal(100)

    def costo_hora_fijo(self, maquina: str) -> Decimal:
        return Decimal(300)

    def velocidad_ideal_por_hora(self, maquina: str) -> Decimal:
        return Decimal(1000)

    def disponibilidad(self, maquina: str) -> Decimal:
        return self._a

    def performance(self, maquina: str) -> Decimal:
        return Decimal("0.5")

    def horas_de_preparacion(self, maquina: str) -> Decimal:
        return Decimal(1)

    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        return Decimal(1)

    def calidad(self, bolsas: int) -> Decimal:
        return Decimal("0.5")

    def ancho_maximo_de_bobina_cm(self) -> Decimal:
        return Decimal(104)

    def solapa_cm(self) -> Decimal:
        return Decimal(3)


def test_bolsas_buenas_por_hora() -> None:
    m = MaquinaFalsa()
    # 1000 x 0,8 x 0,5 x 0,5 = 200
    assert bolsas_buenas_por_hora("m1", 1000, m, m) == Decimal(200)


def test_mano_de_obra_variable_reparte_la_preparacion() -> None:
    m = MaquinaFalsa()
    # 100 x (1/1000 + 1/200) = 0,6
    assert mano_de_obra_variable("m1", 1000, m, m) == Decimal("0.6")


def test_el_costo_por_bolsa_baja_con_el_volumen() -> None:
    m = MaquinaFalsa()
    assert mano_de_obra_variable("m1", 10000, m, m) < mano_de_obra_variable("m1", 1000, m, m)


def test_mano_de_obra_fija_absorbida_usa_el_costo_fijo() -> None:
    m = MaquinaFalsa()
    assert mano_de_obra_fija_absorbida("m1", 1000, m, m) == Decimal("1.8")


@pytest.mark.parametrize("bolsas", [0, -5])
def test_tirada_sin_bolsas_falla(bolsas: int) -> None:
    m = MaquinaFalsa()
    with pytest.raises(ValueError):
        mano_de_obra_variable("m1", bolsas, m, m)


def test_maquina_sin_produccion_falla() -> None:
    m = MaquinaFalsa("0")
    with pytest.raises(ValueError):
        mano_de_obra_variable("m1", 1000, m, m)
