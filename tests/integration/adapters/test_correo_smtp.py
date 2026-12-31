# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_correo_smtp.py
from __future__ import annotations

import smtplib
from dataclasses import replace
from email import message_from_bytes
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.policy import default
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.correo.smtp import CorreoSmtpGateway
from src.domain.cotizaciones.entities import Mensaje
from src.domain.cotizaciones.exceptions import ErrorDeEnvio


class ConexionFalsa:
    def __init__(self, sesion: list[str], falla: Exception | None = None) -> None:
        self.sesion = sesion
        self.falla = falla
        self.enviados: list[EmailMessage] = []
        self.destinatarios: list[list[str]] = []

    def __enter__(self) -> ConexionFalsa:
        self.sesion.append("conectar")
        return self

    def __exit__(self, *args: object) -> None:
        self.sesion.append("cerrar")

    def ehlo(self) -> None:
        self.sesion.append("ehlo")

    def starttls(self, *, context: Any) -> None:
        self.sesion.append("starttls")

    def login(self, usuario: str, contrasena: str) -> None:
        self.sesion.append(f"login:{usuario}")

    def send_message(self, mensaje: EmailMessage, *, to_addrs: list[str]) -> None:
        if self.falla:
            raise self.falla
        self.enviados.append(mensaje)
        self.destinatarios.append(to_addrs)


def _mensaje() -> Mensaje:
    return Mensaje(
        destinatario="destino@ejemplo.test",
        asunto="Cotización web · Ana Ficticia",
        texto="texto plano",
        html="<p>html</p>",
        responder_a="ana@ejemplo.test",
    )


def _correo(conexion: ConexionFalsa, **kwargs: Any) -> CorreoSmtpGateway:
    return CorreoSmtpGateway(
        host="smtp.ejemplo.test",
        puerto=587,
        remitente="web@ejemplo.test",
        fabrica=lambda *a, **k: conexion,
        **kwargs,
    )


def test_envia_multiparte_con_cabeceras_correctas() -> None:
    sesion: list[str] = []
    conexion = ConexionFalsa(sesion)
    _correo(conexion, usuario="web@ejemplo.test", contrasena="clave-de-prueba").enviar(_mensaje())
    assert sesion == ["conectar", "ehlo", "starttls", "ehlo", "login:web@ejemplo.test", "cerrar"]
    enviado = conexion.enviados[0]
    assert enviado["To"] == "destino@ejemplo.test"
    assert enviado["Reply-To"] == "ana@ejemplo.test"
    assert enviado["From"] == "MadyPack <web@ejemplo.test>"
    assert enviado.get_content_type() == "multipart/alternative"
    partes = {p.get_content_type() for p in enviado.iter_parts()}
    assert partes == {"text/plain", "text/html"}


def test_sin_usuario_no_intenta_login() -> None:
    sesion: list[str] = []
    _correo(ConexionFalsa(sesion), starttls=False).enviar(_mensaje())
    assert sesion == ["conectar", "cerrar"]


def test_error_de_smtp_se_traduce_sin_detalle_personal() -> None:
    conexion = ConexionFalsa([], falla=smtplib.SMTPRecipientsRefused({"x": (550, b"no")}))
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(conexion).enviar(_mensaje())
    assert "destino@ejemplo.test" not in str(info.value)


def test_error_de_red_es_error_de_envio() -> None:
    conexion = ConexionFalsa([], falla=OSError("sin red"))
    with pytest.raises(ErrorDeEnvio):
        _correo(conexion).enviar(_mensaje())


def test_error_de_autenticacion_lleva_tipo_y_codigo_smtp() -> None:
    falla = smtplib.SMTPAuthenticationError(535, b"5.7.8 Error: authentication failed")
    conexion = ConexionFalsa([], falla=falla)
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(conexion).enviar(_mensaje())
    assert info.value.tipo == "SMTPAuthenticationError"
    assert info.value.codigo == 535
    assert info.value.detalle == "5.7.8 Error: authentication failed"


def test_error_de_red_lleva_tipo_sin_codigo() -> None:
    conexion = ConexionFalsa([], falla=OSError("sin red"))
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(conexion).enviar(_mensaje())
    assert info.value.tipo == "OSError"
    assert info.value.codigo is None
    assert info.value.detalle == ""


def test_detalle_del_servidor_quita_las_direcciones() -> None:
    falla = smtplib.SMTPDataError(550, b"5.1.1 <destino@ejemplo.test> rejected")
    conexion = ConexionFalsa([], falla=falla)
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(conexion).enviar(_mensaje())
    assert info.value.codigo == 550
    assert "@" not in info.value.detalle
    assert "destino@ejemplo.test" not in info.value.detalle
    assert "dirección" in info.value.detalle


def test_asunto_con_acentos_se_codifica() -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(_mensaje())
    cabecera = conexion.enviados[0]["Subject"]
    assert str(make_header(decode_header(str(cabecera)))) == "Cotización web · Ana Ficticia"


def test_cada_correo_va_a_un_solo_destinatario() -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(_mensaje())
    assert conexion.destinatarios == [["destino@ejemplo.test"]]


@pytest.mark.parametrize(
    "destinatario", ["", "sin-arroba", "Ana <ana@ejemplo.test>", "a@b", "a b@c.d"]
)
def test_sin_un_destinatario_valido_no_se_conecta(destinatario: str) -> None:
    sesion: list[str] = []
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(ConexionFalsa(sesion)).enviar(replace(_mensaje(), destinatario=destinatario))
    assert info.value.tipo == "DestinatarioInvalido"
    assert sesion == []


def test_el_asunto_va_en_un_renglon() -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(replace(_mensaje(), asunto="Cotización\nweb"))
    assert conexion.enviados[0]["Subject"] == "Cotización web"


@pytest.mark.parametrize("texto", ["=?utf-8?b?/w==?=", "=?utf-8?q?hola?=", "a==?b"])
def test_el_asunto_sale_literal(texto: str) -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(replace(_mensaje(), asunto=f"Cotización web · {texto}"))
    recibido = message_from_bytes(conexion.enviados[0].as_bytes(), policy=default)
    assert recibido["Subject"] == f"Cotización web · {texto}".replace("=?", "= ?")


def test_un_dato_que_no_entra_en_la_cabecera_es_un_error_de_envio() -> None:
    sesion: list[str] = []
    with pytest.raises(ErrorDeEnvio) as info:
        _correo(ConexionFalsa(sesion)).enviar(replace(_mensaje(), responder_a="a\nb"))
    assert info.value.tipo == "ValueError"
    assert sesion == []


def test_sin_direccion_de_respuesta_no_lleva_la_cabecera() -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(replace(_mensaje(), responder_a=""))
    assert "Reply-To" not in conexion.enviados[0]


def test_sin_html_sale_solo_texto() -> None:
    conexion = ConexionFalsa([])
    _correo(conexion).enviar(replace(_mensaje(), html="", responder_a=""))
    enviado = conexion.enviados[0]
    assert enviado.get_content_type() == "text/plain"
    assert enviado.get_content().strip() == "texto plano"
