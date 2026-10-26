from __future__ import annotations

from datetime import UTC, datetime
from html import escape

from cotizaciones.application.mensajes import WHATSAPP_URL, mensaje_confirmacion
from cotizaciones.application.modelos import Registro
from cotizaciones.domain.cotizacion import Cotizacion

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def _registro() -> Registro:
    cot = Cotizacion(
        nombre="Ana Pérez",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        cantidad=1000,
        tamano="22 x 10 x 30",
        manija="Sin manija",
        papel="Kraft",
        logo="Sin logo",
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
