# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_carga_mano_obra_y_gastos_fijos.py
"""Carga de mano de obra y gastos fijos del contador (#115). Valores ficticios."""

import copy
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.costeo.gateways.parametros_json import ParametrosJsonGateway
from src.adapters.costeo.gateways.parametros_yaml import (
    CLAVES_GASTOS_FIJOS,
    cargar_gastos_fijos,
)
from src.domain.costeo.value_objects import GrupoDeCosto
from src.infrastructure.mysql.repositories.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)

from tests.unit.presupuestador.costeo.test_costo_de_combinacion import DATOS

GASTOS_FIJOS_VALIDOS: dict[str, Any] = {
    "gastos_fijos": {
        "mano_de_obra": "1200000",
        "electricidad": "350000",
        "administrativos": "450000",
    }
}


@pytest.mark.parametrize(
    "campo",
    [
        "costo_hora_variable",
        "costo_hora_fijo",
        "velocidad_ideal_por_hora",
        "disponibilidad",
        "performance",
        "horas_de_preparacion",
    ],
)
def test_mano_de_obra_rechaza_pendiente_en_todos_sus_campos(campo: str) -> None:
    datos = copy.deepcopy(DATOS)
    datos["maquinas"]["m1"][campo] = "PENDIENTE"
    with pytest.raises(ValueError, match="PENDIENTE"):
        ParametrosJsonGateway(datos)


def test_gastos_fijos_carga_los_tres_grupos_y_rechaza_pendiente_o_invalido() -> None:
    cargados = cargar_gastos_fijos(GASTOS_FIJOS_VALIDOS)
    assert cargados == {
        GrupoDeCosto.MANO_DE_OBRA: Decimal("1200000"),
        GrupoDeCosto.ELECTRICIDAD: Decimal("350000"),
        GrupoDeCosto.ADMINISTRATIVOS: Decimal("450000"),
    }

    with pytest.raises(ValueError, match="gastos_fijos"):
        cargar_gastos_fijos({})

    pendiente = copy.deepcopy(GASTOS_FIJOS_VALIDOS)
    pendiente["gastos_fijos"]["electricidad"] = "PENDIENTE"
    with pytest.raises(ValueError, match="PENDIENTE"):
        cargar_gastos_fijos(pendiente)

    negativo = copy.deepcopy(GASTOS_FIJOS_VALIDOS)
    negativo["gastos_fijos"]["administrativos"] = "-100"
    with pytest.raises(ValueError, match="negativo"):
        cargar_gastos_fijos(negativo)

    invalido = copy.deepcopy(GASTOS_FIJOS_VALIDOS)
    invalido["gastos_fijos"]["mano_de_obra"] = "secreto-no-numero"
    with pytest.raises(ValueError, match="mano_de_obra") as err:
        cargar_gastos_fijos(invalido)
    assert "secreto-no-numero" not in str(err.value)


def test_gastos_fijos_se_registran_con_vigencia_en_repositorio_de_valores() -> None:
    repo = RepositorioDeValoresEnMemoria()
    ahora = datetime(2026, 12, 14, 12, 0)
    desde = date(2026, 12, 1)
    cargados = cargar_gastos_fijos(GASTOS_FIJOS_VALIDOS)

    for grupo, monto in cargados.items():
        repo.registrar(CLAVES_GASTOS_FIJOS[grupo], str(monto), desde, "administracion", ahora)

    vigente = repo.vigente(CLAVES_GASTOS_FIJOS[GrupoDeCosto.ELECTRICIDAD], date(2026, 12, 14))
    assert vigente is not None
    assert vigente.contenido == "350000"
    assert repo.vigente(CLAVES_GASTOS_FIJOS[GrupoDeCosto.ELECTRICIDAD], date(2026, 11, 30)) is None
