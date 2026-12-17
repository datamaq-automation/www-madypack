# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

import jinja2
import pytest

from application.cotizaciones.mappers.mensajes import (
    mensaje_al_cliente,
    mensaje_madypack,
)
from domain.cotizaciones.entities import Registro
from domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from infrastructure.plantillas.entorno import renderizar

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def _registro(
    canal: Literal["formulario", "correo", "asistente"] = "formulario",
    nombre: str = "Ana <script>Pérez",
) -> Registro:
    return Registro(
        cotizacion=Cotizacion(
            nombre=nombre,
            empresa="Empresa & Co",
            email="ana@ejemplo.test",
            celular="1100000000",
            bolsas=(LineaBolsa("Kraft", "Sin manija", "22 x 10 x 30 cm", "Sin logo", 1000),),
            comentarios="Consulta <test>",
            acepta_promociones=False,
        ),
        clave="clave-prueba",
        creada_en=AHORA,
        consentimiento_at=AHORA,
        consentimiento_version="v1",
        ip_hash="hash",
        canal_entrada=canal,
    )


def test_plantillas_correos_renderizan_y_escapan_html() -> None:
    cotizacion_interna = mensaje_madypack(
        _registro("formulario"), "ventas@ejemplo.test", renderizar=renderizar
    )
    consulta_interna = mensaje_madypack(
        _registro("correo"), "ventas@ejemplo.test", renderizar=renderizar
    )
    confirmacion = mensaje_al_cliente(
        _registro("formulario"), "respuestas@ejemplo.test", renderizar=renderizar
    )
    whatsapp = mensaje_al_cliente(
        _registro("correo"), "respuestas@ejemplo.test", renderizar=renderizar
    )
    prueba_smtp = renderizar("correos/prueba_smtp.html.j2", {"fecha": "23/10/2026 12:00"})

    for html in (
        cotizacion_interna.html,
        consulta_interna.html,
        confirmacion.html,
        whatsapp.html,
        prueba_smtp,
    ):
        assert html.startswith("<!DOCTYPE html>")
        assert "<script>" not in html

    assert "Nueva solicitud de cotización" in cotizacion_interna.html
    assert "Nueva consulta (Escribinos)" in consulta_interna.html
    assert "Recibimos tu solicitud de cotización" in confirmacion.html
    assert "Consultar por WhatsApp" in whatsapp.html
    assert "Prueba de correo de MadyPack" in prueba_smtp


@pytest.mark.parametrize(
    "plantilla",
    [
        "correos/cotizacion_interna.html.j2",
        "correos/consulta_interna.html.j2",
        "correos/confirmacion_cliente.html.j2",
        "correos/whatsapp_consulta.html.j2",
        "correos/prueba_smtp.html.j2",
    ],
)
def test_plantillas_correos_exigen_variables_con_strict_undefined(plantilla: str) -> None:
    with pytest.raises(jinja2.UndefinedError):
        renderizar(plantilla, {})
