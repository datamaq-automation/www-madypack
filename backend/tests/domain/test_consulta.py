"""Validación de «Escribinos» (SPEC 20): contacto más un mensaje obligatorio, sin bolsas."""

from __future__ import annotations

import pytest

from cotizaciones.domain.cotizacion import (
    LARGO_MENSAJE_CONSULTA,
    ErroresDeValidacion,
    validar_consulta,
)

BASE = {"nombre": "Ana Ficticia", "email": "ana@ejemplo.test", "mensaje": "Hola"}


def test_una_consulta_minima_es_valida_y_no_tiene_bolsas() -> None:
    consulta = validar_consulta(BASE)
    assert consulta.bolsas == ()
    assert consulta.total == 0
    assert consulta.comentarios == "Hola"
    assert consulta.acepta_promociones is False


def test_el_mensaje_se_recorta_al_largo_maximo() -> None:
    consulta = validar_consulta({**BASE, "mensaje": "a" * (LARGO_MENSAJE_CONSULTA + 50)})
    assert len(consulta.comentarios) == LARGO_MENSAJE_CONSULTA


def test_ignora_campos_de_bolsas_aunque_vengan() -> None:
    assert validar_consulta({**BASE, "bolsas[0][cantidad]": "5"}).bolsas == ()


@pytest.mark.parametrize(
    ("cambios", "errores"),
    [
        ({"mensaje": ""}, ["mensaje"]),
        ({"nombre": "", "mensaje": " \n "}, ["mensaje", "nombre"]),
        ({"celular": "123"}, ["celular"]),
    ],
)
def test_errores_de_validacion(cambios: dict[str, str], errores: list[str]) -> None:
    with pytest.raises(ErroresDeValidacion) as exc:
        validar_consulta({**BASE, **cambios})
    assert exc.value.campos == errores


def test_acepta_novedades_como_el_formulario() -> None:
    assert validar_consulta({**BASE, "novedades": "Sí"}).acepta_promociones is True
