"""Sistemas de costo: alcance, pendiente sin sumar cero, vigente y agregar sin tocar los existentes.

Valores de ejemplo, ficticios: ningún monto es real.
"""

from dataclasses import replace
from decimal import Decimal

from presupuestador.costeo.dominio.sistemas.sistemas import (
    COMPLETO_INTEGRAL,
    COMPLETO_POR_ABSORCION,
    SISTEMA_VIGENTE,
    VARIABLE_RESULTANTE,
    Alcance,
    ElementosDelCosto,
    _Sistema,
    elementos_del_alcance,
)

D = Decimal
# Ejemplos ficticios por elemento.
COMPLETO = ElementosDelCosto(
    papel=D("10"),
    pegamento=D("2"),
    mano_de_obra_directa=D("3"),
    manija_y_logo=D("1"),
    indirectos_de_produccion=D("4"),
    administracion=D("5"),
    comercializacion=D("6"),
    financieros=D("7"),
)


def test_el_vigente_es_el_integral_normalizado() -> None:
    assert SISTEMA_VIGENTE.nombre == "completo-integral"


def test_el_alcance_variable_es_solo_lo_variable() -> None:
    assert elementos_del_alcance(Alcance.VARIABLE) == {
        "papel",
        "pegamento",
        "mano_de_obra_directa",
        "manija_y_logo",
    }


def test_el_integral_suma_los_cuatro_grupos() -> None:
    # Ejemplo: 10 + 2 + 3 + 1 + 4 + 5 + 6 + 7 = 38
    assert COMPLETO_INTEGRAL.costo(COMPLETO) == D("38")


def test_absorcion_no_incluye_administracion_comercializacion_ni_financieros() -> None:
    # Ejemplo: 10 + 2 + 3 + 1 + 4 = 20
    assert COMPLETO_POR_ABSORCION.costo(COMPLETO) == D("20")


def test_variable_solo_suma_lo_variable() -> None:
    # Ejemplo: 10 + 2 + 3 + 1 = 16
    assert VARIABLE_RESULTANTE.costo(COMPLETO) == D("16")


def test_un_elemento_pendiente_deja_el_costo_pendiente_y_no_suma_cero() -> None:
    sin_comercializacion = replace(COMPLETO, comercializacion=None)
    assert COMPLETO_INTEGRAL.costo(sin_comercializacion) is None
    # Pero absorción no necesita comercialización: sigue calculando.
    assert COMPLETO_POR_ABSORCION.costo(sin_comercializacion) == D("20")


def test_agregar_un_sistema_no_cambia_los_existentes() -> None:
    nuevo = _Sistema("variable-normalizado-de-prueba", elementos_del_alcance(Alcance.VARIABLE))
    assert nuevo.costo(COMPLETO) == D("16")
    assert COMPLETO_INTEGRAL.costo(COMPLETO) == D("38")
    assert COMPLETO_POR_ABSORCION.costo(COMPLETO) == D("20")


def test_agregar_un_elemento_al_alcance_no_cambia_los_sistemas_que_no_lo_incluyen() -> None:
    # Ejemplo: un elemento nuevo fuera del alcance de absorción no lo modifica.
    alcance_absorcion = elementos_del_alcance(Alcance.PRODUCCION)
    assert "financieros" not in alcance_absorcion
    assert COMPLETO_POR_ABSORCION.costo(COMPLETO) == D("20")
