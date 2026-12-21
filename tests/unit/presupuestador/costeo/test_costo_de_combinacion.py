# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_costo_de_combinacion.py
"""Costo de las 88 combinaciones con parámetros ficticios: ningún monto real."""

from decimal import Decimal
from typing import Any

import pytest
from src.adapters.costeo.gateways.parametros_combinacion_json import (
    ParametrosDeCombinacionJsonGateway,
)
from src.adapters.costeo.gateways.parametros_json import ParametrosJsonGateway
from src.application.costeo.use_cases.costo_de_combinacion import (
    CostoDeCombinacion,
    formato_de_combinacion,
)
from src.domain.compartido.value_objects import Combinacion
from src.domain.costeo.services import Costeador

from tests.unit.catalogo.vigente import CATALOGO, LIMITES, PAPELES

DATOS: dict[str, Any] = {
    "solapa_cm": "3",
    "ancho_maximo_de_bobina_cm": "104",
    "precio_del_kilo_de_papel": {"marron": "10", "blanco": "12"},
    "calidad_por_tirada": [{"menos_de_bolsas": None, "q": "0.5"}],
    "maquinas": {
        "m1": {
            "costo_hora_variable": "100",
            "costo_hora_fijo": "300",
            "velocidad_ideal_por_hora": "6000",
            "disponibilidad": "0.8",
            "performance": "0.8",
            "horas_de_preparacion": "1",
        }
    },
    "pegamento": {
        "solapa": {"cobertura_g_m2": "10", "precio_del_kilo": "2"},
        "fondo": {"cobertura_g_m2": "10", "precio_del_kilo": "4"},
    },
    "catalogo": {
        "gramaje_por_papel": {"Kraft marrón": "100", "Kraft blanco": "80"},
        "maquina": "m1",
        "costo_manija_por_bolsa": "1",
        "costo_logo_por_bolsa": "2",
    },
}


def _costo(catalogo: dict[str, Any] | None = None) -> CostoDeCombinacion:
    datos = {**DATOS, "catalogo": {**DATOS["catalogo"], **(catalogo or {})}}
    return CostoDeCombinacion(
        Costeador(ParametrosJsonGateway(datos), LIMITES),
        ParametrosDeCombinacionJsonGateway(datos, PAPELES),
    )


def _bolsa(
    manija: str = "Sin manija", logo: str = "Sin logo", medida: str = "12 x 8 x 19 cm"
) -> Combinacion:
    return CATALOGO.combinacion("Kraft marrón", manija, medida, logo)


def test_el_formato_sale_de_la_medida_del_catalogo_y_el_ancho_12_pasa_a_12_5() -> None:
    formato = formato_de_combinacion(_bolsa(), 100)
    assert (formato.ancho_cm, formato.fuelle_cm, formato.alto_cm) == (
        Decimal("12.5"),
        Decimal(8),
        Decimal(19),
    )
    assert (formato.gramaje, formato.color) == (100, "marron")


def test_las_80_combinaciones_se_pueden_costear_con_todos_los_parametros() -> None:
    costo = _costo()
    costos = [costo.costo_variable(c, 1000) for c in CATALOGO.combinaciones()]
    assert len(costos) == 88 and all(c is not None and c > 0 for c in costos)


def test_la_manija_y_el_logo_suman_su_costo_al_de_la_bolsa_lisa() -> None:
    costo = _costo()
    base = costo.costo_variable(_bolsa(), 1000)
    assert base is not None
    assert costo.costo_variable(_bolsa(manija="Con manija"), 1000) == base + 1
    assert costo.costo_variable(_bolsa(logo="Con logo"), 1000) == base + 2
    assert costo.costo_variable(_bolsa("Con manija", "Con logo"), 1000) == base + 3


@pytest.mark.parametrize(
    ("catalogo", "manija", "logo"),
    [
        ({"costo_manija_por_bolsa": None}, "Con manija", "Sin logo"),
        ({"costo_logo_por_bolsa": None}, "Sin manija", "Con logo"),
    ],
)
def test_sin_el_costo_cargado_la_combinacion_queda_sin_costo(
    catalogo: dict[str, Any], manija: str, logo: str
) -> None:
    assert _costo(catalogo).costo_variable(_bolsa(manija, logo), 1000) is None


def test_una_bolsa_lisa_se_costea_aunque_falten_manija_y_logo() -> None:
    costo = _costo({"costo_manija_por_bolsa": None, "costo_logo_por_bolsa": None})
    assert costo.costo_variable(_bolsa(), 1000) is not None


def test_una_bobina_que_no_entra_en_la_maquina_queda_sin_costo() -> None:
    datos = {**DATOS, "ancho_maximo_de_bobina_cm": "40"}
    costo = CostoDeCombinacion(
        Costeador(ParametrosJsonGateway(datos), LIMITES),
        ParametrosDeCombinacionJsonGateway(datos, PAPELES),
    )
    assert costo.costo_variable(_bolsa(), 1000) is None


@pytest.mark.parametrize("falla", [{"gramaje_por_papel": {"Kraft marrón": "100"}}, {"maquina": ""}])
def test_la_seccion_catalogo_incompleta_falla_al_cargar(falla: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        ParametrosDeCombinacionJsonGateway(
            {**DATOS, "catalogo": {**DATOS["catalogo"], **falla}}, PAPELES
        )


def test_sin_la_seccion_catalogo_falla_al_cargar() -> None:
    with pytest.raises(ValueError):
        ParametrosDeCombinacionJsonGateway({"solapa_cm": "3"}, PAPELES)
