# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/costos_fijos/test_fuente_de_gastos.py
"""GastosRepository: agregación por grupo, cuenta sin mapear falla, vacía = pendiente. Ficticios."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.costeo.entities import FuenteDeGastosVacia
from src.domain.costeo.exceptions import CuentaSinMapear
from src.domain.costeo.services import costos_por_elemento, promedio_mensual_por_grupo
from src.domain.costeo.value_objects import (
    CentroDeCosto,
    GastoMensualPromedio,
    GrupoDeCosto,
    RenglonDeGasto,
)

# Cuentas ficticias (SIM-): nunca reales.
MAPA = {
    "SIM-6001": GrupoDeCosto.ADMINISTRATIVOS,
    "SIM-6002": GrupoDeCosto.ELECTRICIDAD,
}
DIA = date(2026, 10, 5)


def _r(cuenta: str, importe: str) -> RenglonDeGasto:
    return RenglonDeGasto(DIA, cuenta, CentroDeCosto.ADMINISTRACION, Decimal(importe))


def test_el_promedio_suma_por_grupo_y_divide_por_meses() -> None:
    renglones = [_r("SIM-6001", "1000"), _r("SIM-6001", "500"), _r("SIM-6002", "300")]
    promedios = promedio_mensual_por_grupo(renglones, MAPA, meses=3)
    assert promedios[GrupoDeCosto.ADMINISTRATIVOS] == Decimal("500")  # (1000 + 500) / 3
    assert promedios[GrupoDeCosto.ELECTRICIDAD] == Decimal("100")


def test_un_haber_resta_del_gasto() -> None:
    promedios = promedio_mensual_por_grupo(
        [_r("SIM-6001", "1000"), _r("SIM-6001", "-200")], MAPA, 1
    )
    assert promedios[GrupoDeCosto.ADMINISTRATIVOS] == Decimal("800")


def test_una_cuenta_sin_mapear_falla_y_no_se_ignora() -> None:
    with pytest.raises(CuentaSinMapear, match="SIM-9999"):
        promedio_mensual_por_grupo([_r("SIM-9999", "10")], MAPA, 1)


def test_los_meses_deben_ser_positivos() -> None:
    with pytest.raises(ValueError):
        promedio_mensual_por_grupo([], MAPA, 0)


def test_la_fuente_vacia_no_da_renglones() -> None:
    assert FuenteDeGastosVacia().renglones(date(2025, 12, 1), date(2026, 11, 30)) == []


def test_sin_datos_los_grupos_quedan_pendientes_y_no_suman_cero() -> None:
    promedios = promedio_mensual_por_grupo(FuenteDeGastosVacia().renglones(DIA, DIA), MAPA, 12)
    gastos = {
        grupo: GastoMensualPromedio(grupo, promedios.get(grupo), CentroDeCosto.PRODUCCION)
        for grupo in GrupoDeCosto
    }
    por_elemento = costos_por_elemento(gastos, Decimal("100000"))
    assert all(valor is None for valor in por_elemento.values())
