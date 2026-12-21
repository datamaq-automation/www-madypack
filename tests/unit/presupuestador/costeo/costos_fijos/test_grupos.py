# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/costos_fijos/test_grupos.py
"""Costos fijos en tres grupos: mapeo a elementos, reparto por capacidad y pendiente. Valores de
ejemplo."""

from decimal import Decimal

import pytest
from src.domain.costeo.services import costos_por_elemento, elemento_del_grupo, reparto_por_bolsa
from src.domain.costeo.value_objects import (
    CentroDeCosto,
    ElementoDelCosto,
    GastoMensualPromedio,
    GrupoDeCosto,
)

# Ejemplos ficticios: ningún importe es real.
CAP = Decimal("100000")  # bolsas por mes, ejemplo


def _g(
    grupo: GrupoDeCosto, importe: str | None, centro: CentroDeCosto | None = None
) -> GastoMensualPromedio:
    return GastoMensualPromedio(grupo, None if importe is None else Decimal(importe), centro)


def test_electricidad_va_a_indirectos_y_administrativos_a_administracion() -> None:
    assert (
        elemento_del_grupo(GrupoDeCosto.ELECTRICIDAD, None)
        is ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    )
    assert elemento_del_grupo(GrupoDeCosto.ADMINISTRATIVOS, None) is ElementoDelCosto.ADMINISTRACION


def test_mano_de_obra_sigue_el_centro_de_costo() -> None:
    assert elemento_del_grupo(GrupoDeCosto.MANO_DE_OBRA, CentroDeCosto.PRODUCCION) is (
        ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    )
    assert elemento_del_grupo(GrupoDeCosto.MANO_DE_OBRA, CentroDeCosto.ADMINISTRACION) is (
        ElementoDelCosto.ADMINISTRACION
    )


def test_mano_de_obra_sin_centro_queda_pendiente() -> None:
    assert elemento_del_grupo(GrupoDeCosto.MANO_DE_OBRA, None) is None


def test_el_reparto_es_gasto_sobre_capacidad() -> None:
    # Ejemplo: 1 000 000 / 100 000 bolsas = 10,00 por bolsa.
    assert reparto_por_bolsa(_g(GrupoDeCosto.ELECTRICIDAD, "1000000"), CAP) == Decimal("10.00")


def test_sin_gasto_o_sin_capacidad_el_reparto_es_pendiente() -> None:
    assert reparto_por_bolsa(_g(GrupoDeCosto.ELECTRICIDAD, None), CAP) is None
    assert reparto_por_bolsa(_g(GrupoDeCosto.ELECTRICIDAD, "5"), None) is None


def test_un_gasto_negativo_o_una_capacidad_nula_se_rechazan() -> None:
    with pytest.raises(ValueError):
        reparto_por_bolsa(_g(GrupoDeCosto.ELECTRICIDAD, "-1"), CAP)
    with pytest.raises(ValueError):
        reparto_por_bolsa(_g(GrupoDeCosto.ELECTRICIDAD, "1"), Decimal(0))


def test_con_los_tres_grupos_cada_elemento_suma_lo_suyo() -> None:
    gastos = {
        GrupoDeCosto.MANO_DE_OBRA: _g(
            GrupoDeCosto.MANO_DE_OBRA, "2000000", CentroDeCosto.PRODUCCION
        ),
        GrupoDeCosto.ELECTRICIDAD: _g(GrupoDeCosto.ELECTRICIDAD, "1000000"),
        GrupoDeCosto.ADMINISTRATIVOS: _g(GrupoDeCosto.ADMINISTRATIVOS, "500000"),
    }
    por_elemento = costos_por_elemento(gastos, CAP)
    assert por_elemento[ElementoDelCosto.INDIRECTOS_DE_PRODUCCION] == Decimal("30.00")  # 20 + 10
    assert por_elemento[ElementoDelCosto.ADMINISTRACION] == Decimal("5.00")


def test_si_falta_electricidad_sus_indirectos_quedan_pendientes_y_no_suman_cero() -> None:
    gastos = {
        GrupoDeCosto.MANO_DE_OBRA: _g(
            GrupoDeCosto.MANO_DE_OBRA, "2000000", CentroDeCosto.PRODUCCION
        ),
        GrupoDeCosto.ADMINISTRATIVOS: _g(GrupoDeCosto.ADMINISTRATIVOS, "500000"),
    }
    por_elemento = costos_por_elemento(gastos, CAP)
    assert por_elemento[ElementoDelCosto.INDIRECTOS_DE_PRODUCCION] is None


def test_si_falta_mano_de_obra_ningun_elemento_que_pueda_alimentar_se_calcula() -> None:
    gastos = {
        GrupoDeCosto.ELECTRICIDAD: _g(GrupoDeCosto.ELECTRICIDAD, "1000000"),
        GrupoDeCosto.ADMINISTRATIVOS: _g(GrupoDeCosto.ADMINISTRATIVOS, "500000"),
    }
    por_elemento = costos_por_elemento(gastos, CAP)
    assert por_elemento[ElementoDelCosto.INDIRECTOS_DE_PRODUCCION] is None
    assert por_elemento[ElementoDelCosto.ADMINISTRACION] is None


def test_sin_capacidad_todo_es_pendiente() -> None:
    gastos = {
        GrupoDeCosto.MANO_DE_OBRA: _g(GrupoDeCosto.MANO_DE_OBRA, "1", CentroDeCosto.PRODUCCION),
        GrupoDeCosto.ELECTRICIDAD: _g(GrupoDeCosto.ELECTRICIDAD, "1"),
        GrupoDeCosto.ADMINISTRATIVOS: _g(GrupoDeCosto.ADMINISTRATIVOS, "1"),
    }
    assert all(v is None for v in costos_por_elemento(gastos, None).values())
