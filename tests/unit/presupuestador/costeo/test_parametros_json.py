# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_parametros_json.py
"""Adaptador JSON de parámetros: carga el ejemplo ficticio y falla si falta un valor."""

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from src.adapters.costeo.gateways.parametros_json import ParametrosJsonGateway
from src.domain.compartido.value_objects import FormatoBolsa
from src.domain.costeo.services import Costeador

from tests.unit.catalogo.vigente import LIMITES

EJEMPLO = Path(__file__).parents[4] / "docs" / "referencia" / "costeo-parametros-ejemplo.json"


def _datos() -> dict[str, Any]:
    return json.loads(EJEMPLO.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_el_ejemplo_carga_y_alimenta_al_costeador() -> None:
    parametros = ParametrosJsonGateway.desde_archivo(EJEMPLO)
    formato = FormatoBolsa.desde_mm(300, 410, 120, 100, "marron")
    costo = Costeador(parametros, LIMITES).costear(formato, "confeccionadora-1", 10000)
    assert costo.costo_variable > 0
    assert costo.costo_estandar > costo.costo_variable


def test_la_calidad_depende_del_tramo_de_la_tirada() -> None:
    p = ParametrosJsonGateway(_datos())
    assert p.calidad(1000) == Decimal("0.5")
    assert p.calidad(5000) == Decimal("0.6")
    assert p.calidad(50000) == Decimal("0.7")


@pytest.mark.parametrize(
    "quitar",
    [
        "solapa_cm",
        "ancho_maximo_de_bobina_cm",
        "precio_del_kilo_de_papel",
        "calidad_por_tirada",
        "maquinas",
        "pegamento",
    ],
)
def test_falla_al_cargar_si_falta_una_seccion(quitar: str) -> None:
    datos = _datos()
    del datos[quitar]
    with pytest.raises(ValueError):
        ParametrosJsonGateway(datos)


def test_falla_al_cargar_si_falta_un_valor_de_la_maquina() -> None:
    datos = copy.deepcopy(_datos())
    del datos["maquinas"]["confeccionadora-1"]["performance"]
    with pytest.raises(ValueError, match="performance"):
        ParametrosJsonGateway(datos)


def test_maquina_desconocida_falla() -> None:
    with pytest.raises(ValueError, match="desconocida"):
        ParametrosJsonGateway(_datos()).costo_hora_variable("otra")
