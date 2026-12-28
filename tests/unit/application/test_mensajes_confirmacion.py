# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_mensajes_confirmacion.py
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from html import escape

from src.application.cotizaciones.mappers.mensajes import (
    WHATSAPP_MENSAJE,
    mensaje_confirmacion,
    mensaje_madypack,
    url_whatsapp,
)
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.plantillas.entorno import renderizar

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def _registro() -> Registro:
    cot = Cotizacion(
        nombre="Ana Pérez",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        bolsas=(LineaBolsa("Kraft marrón", "Sin manija", "22 x 10 x 30 cm", "Sin logo", 1000),),
        comentarios="",
        acepta_promociones=False,
    )
    return Registro(
        cotizacion=cot,
        clave="clave-de-prueba",
        creada_en=AHORA,
        consentimiento_at=AHORA,
        consentimiento_version="v1",
        ip_hash="hash",
    )


def test_confirmacion_incluye_enlace_de_whatsapp() -> None:
    mensaje = mensaje_confirmacion(
        _registro(), respuestas="cotizacion@madypack.com.ar", renderizar=renderizar
    )

    assert escape(url_whatsapp()) in mensaje.html
    assert "https://api.whatsapp.com/send/?phone=541125794649" in url_whatsapp()
    assert "Consultar por WhatsApp" in mensaje.html


def test_url_whatsapp_codifica_el_mensaje_predefinido_como_se_publico() -> None:
    # Igual que el href que ya estaba en el sitio: si cambia, el botón público cambia.
    esperada = (
        "https://api.whatsapp.com/send/?phone=541125794649"
        "&text=%C2%A1Hola%21%20Estoy%20en%20su%20web%20y%20quiero%20hacerles%20una%20consulta"
        "%20espec%C3%ADfica%20y%20r%C3%A1pida%20sobre%20las%20bolsas%20de%20papel.%20%C2%BFMe%20ayudan%3F"
        "&type=phone_number&app_absent=0&utm_source=web"
    )
    assert url_whatsapp() == esperada


def test_mensaje_predefinido_de_whatsapp_es_el_acordado() -> None:
    assert WHATSAPP_MENSAJE == (
        "¡Hola! Estoy en su web y quiero hacerles una consulta específica y rápida sobre las "
        "bolsas de papel. ¿Me ayudan?"
    )


def test_confirmacion_incluye_la_frase_podes_ignorarlo() -> None:
    mensaje = mensaje_confirmacion(
        _registro(), respuestas="cotizacion@madypack.com.ar", renderizar=renderizar
    )

    assert "Si no fuiste vos, podés ignorarlo." in mensaje.html


def _con_dos_bolsas() -> Registro:
    registro = _registro()
    cot = replace(
        registro.cotizacion,
        comentarios="comentario-privado",
        bolsas=(
            LineaBolsa("Kraft marrón", "Sin manija", "12 x 8 x 19 cm", "Sin logo", 1500),
            LineaBolsa("", "Con manija", "", "", 50),
        ),
    )
    return replace(registro, cotizacion=cot)


def test_mail_a_madypack_detalla_cada_bolsa_y_el_total() -> None:
    mensaje = mensaje_madypack(_con_dos_bolsas(), "destino@ejemplo.test", renderizar=renderizar)

    assert mensaje.asunto == "Cotización web · Ana Pérez · 1.550 u. · 2 tipos de bolsa"
    assert "1) Kraft marrón · Sin manija · 12 x 8 x 19 cm · Sin logo · 1.500 u." in mensaje.texto
    assert "2) papel sin especificar · Con manija · medida sin especificar" in mensaje.texto
    assert "Total: 1.550 unidades" in mensaje.texto
    assert "12 x 8 x 19 cm" in mensaje.html and "1.550" in mensaje.html
    assert "comentario-privado" in mensaje.texto
    assert mensaje.responder_a == "ana@ejemplo.test"


def test_asunto_con_un_solo_tipo_de_bolsa() -> None:
    mensaje = mensaje_madypack(_registro(), "destino@ejemplo.test")

    assert mensaje.asunto == "Cotización web · Ana Pérez · 1.000 u. · 1 tipo de bolsa"


def test_confirmacion_detalla_el_pedido_sin_comentarios_y_responde_a_contacto() -> None:
    mensaje = mensaje_confirmacion(
        _con_dos_bolsas(), respuestas="contacto@madypack.com.ar", renderizar=renderizar
    )

    assert "Total: 1.550 unidades" in mensaje.texto
    assert "12 x 8 x 19 cm" in mensaje.html
    assert "comentario-privado" not in mensaje.texto
    assert "comentario-privado" not in mensaje.html
    assert mensaje.responder_a == "contacto@madypack.com.ar"
