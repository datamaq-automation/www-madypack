# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_corte_e1.py
"""Corte tercerizado (E1) por kg en el costo de la bolsa (R1, R2, R5). Valores ficticios."""

from datetime import date
from decimal import Decimal

import pytest
from src.adapters.costeo.gateways.parametros_json import ParametrosJsonGateway
from src.adapters.costeo.gateways.parametros_yaml import cargar_tarifa_corte_e1
from src.application.costeo.use_cases.ruta_de_combinacion import (
    RUTAS_CON_CORTE_E1,
    UNIDAD_CORTE_E1,
    costo_corte_e1,
    costo_de_bolsa_por_ruta,
)
from src.domain.compartido.value_objects import FormatoBolsa
from src.domain.costeo.services import costo_de_ruta
from src.domain.costeo.value_objects import Etapa, Ruta, TipoEtapa

from tests.unit.catalogo.vigente import CATALOGO, LIMITES, LOGOS, MANIJAS, MEDIDAS, PAPELES
from tests.unit.presupuestador.costeo.test_costo_de_combinacion import DATOS

FECHA = date(2026, 12, 14)
CORTADO = Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion")
IMPRESION = Etapa("impresion-externa", TipoEtapa.EXTERNA, "tercerizacion")
PEGADO = Etapa("pegado-manijas", TipoEtapa.PROPIA, "mano_de_obra_directa")


class _RutasFalsas:
    def __init__(self, rutas: dict[str, Ruta], costos: dict[str, Decimal | None]) -> None:
        self._rutas = rutas
        self._costos = costos

    def ruta_vigente(self, nombre: str, fecha: date) -> Ruta | None:
        return self._rutas.get(nombre)

    def costo_etapa_vigente(self, etapa: str, fecha: date) -> Decimal | None:
        return self._costos.get(etapa)


def test_costo_corte_e1_por_kg_escala_con_el_papel_comprado() -> None:
    parametros = ParametrosJsonGateway(DATOS)
    formato = FormatoBolsa.desde_mm(300, 410, 120, 100, "marron")
    assert UNIDAD_CORTE_E1 == "por_kg"
    assert {"R1", "R2", "R5"} == RUTAS_CON_CORTE_E1

    costo = costo_corte_e1(formato, parametros, 10000, Decimal("50"), LIMITES)
    assert costo is not None and costo > 0


def test_costo_corte_e1_pendiente_devuelve_none_y_negativo_falla() -> None:
    parametros = ParametrosJsonGateway(DATOS)
    formato = FormatoBolsa.desde_mm(300, 410, 120, 100, "marron")

    assert costo_corte_e1(formato, parametros, 10000, None, LIMITES) is None
    with pytest.raises(ValueError, match="negativa"):
        costo_corte_e1(formato, parametros, 10000, Decimal("-1"), LIMITES)


def test_cargar_tarifa_corte_e1_valida_y_rechaza_invalidos() -> None:
    assert cargar_tarifa_corte_e1({}) is None
    assert cargar_tarifa_corte_e1({"corte_tercerizado_e1": {"tarifa_por_kg": "PENDIENTE"}}) is None
    assert cargar_tarifa_corte_e1(
        {"corte_tercerizado_e1": {"unidad": "por_kg", "tarifa_por_kg": "42.5"}}
    ) == Decimal("42.5")

    with pytest.raises(ValueError, match="por_kg"):
        cargar_tarifa_corte_e1({"corte_tercerizado_e1": {"unidad": "por_bobina"}})
    with pytest.raises(ValueError, match="tarifa_por_kg") as err:
        cargar_tarifa_corte_e1({"corte_tercerizado_e1": {"tarifa_por_kg": "secreto-malo"}})
    assert "secreto-malo" not in str(err.value)
    with pytest.raises(ValueError, match="negativo"):
        cargar_tarifa_corte_e1({"corte_tercerizado_e1": {"tarifa_por_kg": "-5"}})


def test_e1_entra_en_el_costo_de_r1_r2_y_r5_y_queda_pendiente_si_falta() -> None:
    r1 = Ruta("R1", (CORTADO, PEGADO, IMPRESION), True, True, False)
    r2 = Ruta("R2", (CORTADO, IMPRESION), False, True, False)
    r5 = Ruta("R5", (CORTADO, PEGADO), True, False, True)
    rutas = _RutasFalsas(
        {"R1": r1, "R2": r2},
        {"cortado": None, "pegado-manijas": Decimal("4"), "impresion-externa": Decimal("5")},
    )
    comb_r1 = CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[1])
    comb_r2 = CATALOGO.combinacion(PAPELES[0], MANIJAS[1], MEDIDAS[0], LOGOS[1])

    assert costo_de_bolsa_por_ruta(comb_r1, FECHA, rutas) is None
    assert costo_de_bolsa_por_ruta(comb_r2, FECHA, rutas) is None
    assert costo_de_bolsa_por_ruta(comb_r1, FECHA, rutas, corte_e1_por_bolsa=Decimal("2")) == (
        Decimal("11")
    )
    assert costo_de_bolsa_por_ruta(comb_r2, FECHA, rutas, corte_e1_por_bolsa=Decimal("2")) == (
        Decimal("7")
    )
    assert costo_de_ruta(r5, {"cortado": Decimal("2"), "pegado-manijas": Decimal("4")}) == (
        Decimal("6")
    )
    assert costo_de_ruta(r5, {"cortado": None, "pegado-manijas": Decimal("4")}) is None
