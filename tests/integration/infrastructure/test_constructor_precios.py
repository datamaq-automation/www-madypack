# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_constructor_precios.py
"""Carga dinámica del constructor de precios (PRECIOS_CONSTRUCTOR): validación al arrancar."""

from __future__ import annotations

import pytest
from src.infrastructure.fastapi.dependencies import constructor_precios as cp
from src.infrastructure.fastapi.dependencies.constructor_precios import ConstructorInvalido

from tests.unit.catalogo.vigente import CATALOGO


def test_vacia_significa_sin_precios() -> None:
    assert cp.cargar(None) is None
    assert cp.cargar("   ") is None
    configuracion = cp.desde_entorno(None, CATALOGO)
    assert configuracion.resumen() == {
        "fuente": "sin_precios",
        "combinaciones_con_valor": 0,
        "combinaciones": 88,
    }


def test_el_constructor_de_composicion_se_carga_y_devuelve_precios_y_resumen() -> None:
    configuracion = cp.desde_entorno("src.infrastructure.composicion.precios:construir", CATALOGO)
    assert callable(configuracion.precios.precio_unitario)
    assert set(configuracion.resumen()) >= {"fuente", "combinaciones_con_valor", "combinaciones"}


@pytest.mark.parametrize(
    "valor",
    [
        "src.infrastructure.composicion.precios",
        ":construir",
        "src.infrastructure.composicion.precios:",
    ],
)
def test_sin_la_forma_modulo_funcion_no_arranca(valor: str) -> None:
    with pytest.raises(ConstructorInvalido, match="modulo:funcion"):
        cp.cargar(valor)


@pytest.mark.parametrize(
    "valor",
    ["os:getcwd", "presupuestador.costeo.x:precios_desde_entorno"],
)
def test_un_modulo_fuera_del_paquete_permitido_no_arranca(valor: str) -> None:
    with pytest.raises(ConstructorInvalido, match="fuera del paquete permitido"):
        cp.cargar(valor)


def test_un_prefijo_parecido_no_cuenta_como_el_paquete() -> None:
    with pytest.raises(ConstructorInvalido, match="fuera del paquete permitido"):
        cp.cargar("composicion_falsa.precios:construir")


def test_un_modulo_inexistente_dentro_del_paquete_no_arranca() -> None:
    with pytest.raises(ConstructorInvalido, match="no se pudo importar"):
        cp.cargar("src.infrastructure.composicion.no_existe:construir")


def test_una_funcion_inexistente_no_arranca() -> None:
    with pytest.raises(ConstructorInvalido, match="no tiene la función"):
        cp.cargar("src.infrastructure.composicion.precios:no_existe")


def test_algo_que_no_es_invocable_no_arranca() -> None:
    with pytest.raises(ConstructorInvalido, match="no es invocable"):
        cp.cargar("src.infrastructure.composicion.precios:__name__")


def test_un_constructor_que_exige_argumentos_no_arranca() -> None:
    with pytest.raises(ConstructorInvalido, match="sin argumentos"):
        cp.cargar("src.infrastructure.composicion.fuentes_precios:Fuente")


def test_un_resultado_con_la_forma_equivocada_no_arranca() -> None:
    with pytest.raises(ConstructorInvalido, match="precios' y 'resumen"):
        cp.construir(lambda: object())
