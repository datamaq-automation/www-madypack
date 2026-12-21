# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_plantillas_correos.py
from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

import jinja2
import pytest
from src.application.cotizaciones.mappers.mensajes import (
    mensaje_al_cliente,
    mensaje_madypack,
)
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.plantillas.entorno import renderizar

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
    prueba_smtp = renderizar("correos/smtp-test.html.j2", {"fecha": "23/10/2026 12:00"})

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
        "correos/internal-quote.html.j2",
        "correos/internal-inquiry.html.j2",
        "correos/customer-confirmation.html.j2",
        "correos/whatsapp-inquiry.html.j2",
        "correos/smtp-test.html.j2",
    ],
)
def test_plantillas_correos_exigen_variables_con_strict_undefined(plantilla: str) -> None:
    with pytest.raises(jinja2.UndefinedError):
        renderizar(plantilla, {})


def test_correos_sin_style_link_ni_colores_fuera_de_tokens() -> None:
    import re
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[3]
    correos_dir = raiz / "templates" / "correos"
    patron_color = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgb\s*\(|\bhsl\s*\(")
    for archivo in correos_dir.glob("*.html.j2"):
        contenido = archivo.read_text(encoding="utf-8")
        assert "<style" not in contenido.lower(), archivo.name
        assert "<link" not in contenido.lower(), archivo.name
        assert not patron_color.search(contenido), f"color literal en {archivo.name}"

    tokens_css = (raiz / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
    bloque_claro = tokens_css.split("[data-theme", 1)[0]
    tokens_j2 = (correos_dir / "_tokens.j2").read_text(encoding="utf-8")
    css_vars = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{3,8})\b", bloque_claro))
    for nombre, valor in re.findall(r"set\s+([a-z0-9_]+)\s*=\s*\"(#[0-9a-fA-F]{3,8})\"", tokens_j2):
        css_nombre = nombre.replace("_", "-")
        if css_nombre in css_vars:
            assert css_vars[css_nombre].lower() == valor.lower(), nombre
