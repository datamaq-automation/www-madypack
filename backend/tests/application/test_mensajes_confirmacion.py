from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from html import escape

from cotizaciones.application.mensajes import (
    WHATSAPP_URL,
    mensaje_confirmacion,
    mensaje_madypack,
)
from cotizaciones.application.modelos import Registro
from cotizaciones.domain.cotizacion import Cotizacion, LineaBolsa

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
    mensaje = mensaje_confirmacion(_registro(), respuestas="cotizacion@madypack.com.ar")

    assert escape(WHATSAPP_URL) in mensaje.html
    assert "https://api.whatsapp.com/send/?phone=541125794649" in WHATSAPP_URL
    assert "Consultar por WhatsApp" in mensaje.html


def test_confirmacion_incluye_la_frase_podes_ignorarlo() -> None:
    mensaje = mensaje_confirmacion(_registro(), respuestas="cotizacion@madypack.com.ar")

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
    mensaje = mensaje_madypack(_con_dos_bolsas(), "destino@ejemplo.test")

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
    mensaje = mensaje_confirmacion(_con_dos_bolsas(), respuestas="contacto@madypack.com.ar")

    assert "Total: 1.550 unidades" in mensaje.texto
    assert "12 x 8 x 19 cm" in mensaje.html
    assert "comentario-privado" not in mensaje.texto
    assert "comentario-privado" not in mensaje.html
    assert mensaje.responder_a == "contacto@madypack.com.ar"
