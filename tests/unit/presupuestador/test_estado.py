# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/test_estado.py
"""Ciclo de vida del presupuesto: transiciones permitidas y códigos de Xubio."""

import pytest
from src.domain.presupuestos.exceptions import TransicionInvalida
from src.domain.presupuestos.value_objects import EstadoPresupuesto as E

PERMITIDAS = [
    (E.PENDIENTE, E.APROBADO),
    (E.PENDIENTE, E.RECHAZADO),
    (E.APROBADO, E.REMITIDO),
    (E.APROBADO, E.FACTURADO),
    (E.REMITIDO, E.FACTURADO),
]


@pytest.mark.parametrize(("desde", "hasta"), PERMITIDAS)
def test_transicion_permitida(desde: E, hasta: E) -> None:
    assert desde.cambiar_a(hasta) is hasta
    assert desde.puede_pasar_a(hasta)


@pytest.mark.parametrize(
    ("desde", "hasta"),
    [
        (E.PENDIENTE, E.REMITIDO),
        (E.PENDIENTE, E.FACTURADO),
        (E.APROBADO, E.PENDIENTE),
        (E.APROBADO, E.RECHAZADO),
        (E.REMITIDO, E.APROBADO),
        (E.REMITIDO, E.RECHAZADO),
        (E.RECHAZADO, E.APROBADO),
        (E.FACTURADO, E.REMITIDO),
        (E.FACTURADO, E.PENDIENTE),
    ],
)
def test_transicion_invalida_lanza_error(desde: E, hasta: E) -> None:
    assert not desde.puede_pasar_a(hasta)
    with pytest.raises(TransicionInvalida):
        desde.cambiar_a(hasta)


def test_codigos_de_xubio() -> None:
    assert {e.name: e.codigo_xubio for e in E} == {
        "PENDIENTE": -3,
        "APROBADO": -2,
        "RECHAZADO": -7,
        "REMITIDO": -4,
        "FACTURADO": -5,
    }
