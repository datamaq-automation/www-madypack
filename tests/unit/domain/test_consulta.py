# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_consulta.py
"""Validación de «Escribinos» (SPEC 20): contacto más un mensaje obligatorio, sin bolsas."""

from __future__ import annotations

import pytest
from src.domain.cotizaciones.exceptions import ErroresDeValidacion
from src.domain.cotizaciones.services import validar_consulta
from src.domain.cotizaciones.value_objects import LARGO_MENSAJE_CONSULTA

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


NECESIDAD = {"tipo_bolsa": "Kraft con manija 24x32", "cantidad_aprox": "unas 3000"}


def test_sin_exigirla_la_necesidad_es_opcional_y_no_cambia_el_mensaje() -> None:
    assert validar_consulta(BASE).comentarios == BASE["mensaje"]


def test_en_filtro_se_exige_tipo_de_bolsa_y_cantidad_con_un_numero() -> None:
    with pytest.raises(ErroresDeValidacion) as exc:
        validar_consulta(BASE, exigir_necesidad=True)
    assert exc.value.campos == ["cantidad_aprox", "tipo_bolsa"]
    with pytest.raises(ErroresDeValidacion) as exc:
        validar_consulta({**BASE, **NECESIDAD, "cantidad_aprox": "muchas"}, exigir_necesidad=True)
    assert exc.value.campos == ["cantidad_aprox"]


def test_la_necesidad_se_antepone_al_mensaje() -> None:
    consulta = validar_consulta({**BASE, **NECESIDAD}, exigir_necesidad=True)
    assert consulta.comentarios == (
        "Tipo de bolsa: Kraft con manija 24x32\nCantidad aproximada: unas 3000\n\n"
        + BASE["mensaje"]
    )


def test_una_cantidad_sin_numero_se_rechaza_aunque_no_se_exija() -> None:
    with pytest.raises(ErroresDeValidacion) as exc:
        validar_consulta({**BASE, "cantidad_aprox": "muchas"})
    assert exc.value.campos == ["cantidad_aprox"]
