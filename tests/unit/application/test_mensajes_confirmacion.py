# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_mensajes_confirmacion.py
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from html import escape

import pytest
from src.application.cotizaciones.mappers.mensajes import (
    ETIQUETAS_ORIGEN,
    WHATSAPP_MENSAJE,
    mensaje_confirmacion,
    mensaje_madypack,
    url_whatsapp,
)
from src.domain.cotizaciones.entities import Atribucion, CanalEntrada, Registro
from src.domain.cotizaciones.services import atribucion_desde
from src.domain.cotizaciones.value_objects import CANALES, Cotizacion, LineaBolsa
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


def _con_origen(**datos: str) -> Registro:
    return replace(_registro(), atribucion=atribucion_desde(datos))


@pytest.mark.parametrize(
    ("datos", "origen"),
    [
        ({"gclid": "Clic-123", "referrer": "www.google.com"}, "Google Ads"),
        ({"utm_source": "instagram", "utm_medium": "paid_social"}, "Meta"),
        ({"referrer": "www.google.com"}, "Google o Bing (orgánico)"),
        ({"referrer": "www.bing.com"}, "Google o Bing (orgánico)"),
        ({"pagina_entrada": "/"}, "Directo"),
        ({"referrer": "chatgpt.com"}, "Asistente de IA"),
        ({"referrer": "blog.ejemplo.test"}, "Otro"),
        ({}, "sin dato"),
    ],
)
def test_el_correo_interno_muestra_el_origen(datos: dict[str, str], origen: str) -> None:
    mensaje = mensaje_madypack(_con_origen(**datos), "destino@ejemplo.test", renderizar=renderizar)
    assert f"\nOrigen: {origen}\n" in mensaje.texto
    assert f">{origen}</td>" in mensaje.html
    assert "Campaña" not in mensaje.texto + mensaje.html


def test_una_cotizacion_guardada_sin_atribucion_dice_sin_dato() -> None:
    mensaje = mensaje_madypack(
        replace(_registro(), atribucion=Atribucion()), "destino@ejemplo.test"
    )
    assert "\nOrigen: sin dato\n" in mensaje.texto


def test_cada_canal_tiene_su_etiqueta() -> None:
    assert set(ETIQUETAS_ORIGEN) == set(CANALES)


def test_la_campana_se_muestra_escapada_y_el_gclid_nunca() -> None:
    registro = _con_origen(gclid="Clic-123", utm_campaign="bolsas <b>kraft</b>\nX: 1")
    mensaje = mensaje_madypack(registro, "destino@ejemplo.test", renderizar=renderizar)
    assert "\nCampaña: bolsas <b>kraft</b>X: 1\n" in mensaje.texto
    assert "bolsas &lt;b&gt;kraft&lt;/b&gt;" in mensaje.html
    assert "Clic-123" not in mensaje.asunto + mensaje.texto + mensaje.html


def test_la_confirmacion_al_visitante_no_lleva_el_origen() -> None:
    registro = _con_origen(gclid="Clic-123", utm_campaign="campania-interna")
    mensaje = mensaje_confirmacion(registro, "respuestas@ejemplo.test", renderizar=renderizar)
    for dato in ("Origen", "Google Ads", "campania-interna", "Clic-123"):
        assert dato not in mensaje.asunto + mensaje.texto + mensaje.html


def _consulta(canal: CanalEntrada, email: str = "ana@ejemplo.test") -> Registro:
    """Consulta sin pedido, como las de «Escribinos» o las de un anuncio."""
    r = _registro()
    cot = replace(r.cotizacion, bolsas=(), email=email, comentarios="Necesito bolsas")
    return replace(r, cotizacion=cot, canal_entrada=canal, atribucion=Atribucion(gclid="abc"))


def test_el_correo_de_un_anuncio_dice_de_donde_llego() -> None:
    mensaje = mensaje_madypack(_consulta("anuncio"), "ventas@ejemplo.test", renderizar=renderizar)
    assert mensaje.asunto == "Consulta de anuncio · Ana Pérez"
    assert mensaje.responder_a == "ana@ejemplo.test"
    for cuerpo in (mensaje.texto, mensaje.html):
        assert "Nueva consulta de un anuncio" in cuerpo
        assert "Google Ads" in cuerpo and "Necesito bolsas" in cuerpo
        assert "Escribinos" not in cuerpo and "abc" not in cuerpo  # el gclid no se muestra
    assert "Respondé este mail" in mensaje.html


@pytest.mark.parametrize("email", ["", "ana arroba ejemplo"])
def test_sin_un_email_valido_el_correo_avisa_que_no_se_puede_responder(email: str) -> None:
    mensaje = mensaje_madypack(
        _consulta("anuncio", email=email), "v@ejemplo.test", renderizar=renderizar
    )
    assert mensaje.responder_a == ""
    assert "No dejó un e-mail válido" in mensaje.html and "Respondé este mail" not in mensaje.html


@pytest.mark.parametrize(
    ("celular", "aviso"), [("11 5555-0123", "Usá el celular."), ("", "Tampoco dejó un celular.")]
)
def test_sin_email_solo_manda_al_celular_si_lo_dejo(celular: str, aviso: str) -> None:
    consulta = _consulta("anuncio", email="")
    consulta = replace(consulta, cotizacion=replace(consulta.cotizacion, celular=celular))
    assert aviso in mensaje_madypack(consulta, "v@ejemplo.test", renderizar=renderizar).html


def test_un_canal_desconocido_igual_llega_a_ventas_con_lo_que_trae() -> None:
    sin_pedido = mensaje_madypack(_consulta("otro"), "v@ejemplo.test", renderizar=renderizar)
    assert sin_pedido.asunto == "Consulta · Ana Pérez" and "Necesito bolsas" in sin_pedido.texto
    con_pedido = mensaje_madypack(replace(_registro(), canal_entrada="otro"), "v@ejemplo.test")
    assert con_pedido.asunto.startswith("Cotización web") and "Kraft marrón" in con_pedido.texto


def test_el_correo_de_escribinos_no_cambia() -> None:
    mensaje = mensaje_madypack(_consulta("correo"), "v@ejemplo.test", renderizar=renderizar)
    assert mensaje.asunto == "Consulta web (Escribinos) · Ana Pérez"
    assert (
        "Nueva consulta (Escribinos)" in mensaje.html and "Enviada desde la web el" in mensaje.html
    )
    assert "Origen" not in mensaje.html


@pytest.mark.parametrize("canal", ["formulario", "anuncio"])
def test_el_correo_interno_lleva_el_numero_y_el_del_cliente_no(canal: CanalEntrada) -> None:
    registro = replace(_consulta(canal) if canal == "anuncio" else _registro(), id=1234)
    interno = mensaje_madypack(registro, "ventas@ejemplo.test", renderizar=renderizar)
    assert " N.º 1234 · Ana Pérez" in interno.asunto
    assert "Número: 1234" in interno.texto and "1234" in interno.html
    cliente = mensaje_confirmacion(registro, "ventas@ejemplo.test", renderizar=renderizar)
    assert "1234" not in cliente.asunto + cliente.texto + cliente.html
