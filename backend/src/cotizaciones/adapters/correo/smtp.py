"""Correo por SMTP. Solo se usa si MAIL_HABILITADO=true. Nunca loguea contenido ni direcciones."""

from __future__ import annotations

import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any

from cotizaciones.application.modelos import Mensaje
from cotizaciones.application.puertos import ErrorDeEnvio


class CorreoSMTP:
    def __init__(
        self,
        host: str,
        puerto: int,
        remitente: str,
        usuario: str = "",
        contrasena: str = "",
        starttls: bool = True,
        timeout: float = 15.0,
        fabrica: Callable[..., Any] = smtplib.SMTP,
    ) -> None:
        self._host = host
        self._puerto = puerto
        self._remitente = remitente
        self._usuario = usuario
        self._contrasena = contrasena
        self._starttls = starttls
        self._timeout = timeout
        self._fabrica = fabrica

    def enviar(self, mensaje: Mensaje) -> None:
        cabecera = EmailMessage()
        cabecera["Subject"] = mensaje.asunto
        cabecera["From"] = f"MadyPack <{self._remitente}>"
        cabecera["To"] = mensaje.destinatario
        cabecera["Reply-To"] = mensaje.responder_a
        cabecera.set_content(mensaje.texto)
        cabecera.add_alternative(mensaje.html, subtype="html")
        try:
            with self._fabrica(self._host, self._puerto, timeout=self._timeout) as conexion:
                if self._starttls:
                    conexion.ehlo()
                    conexion.starttls(context=ssl.create_default_context())
                    conexion.ehlo()
                if self._usuario:
                    conexion.login(self._usuario, self._contrasena)
                conexion.send_message(cabecera)
        except (smtplib.SMTPException, OSError) as exc:
            # Sin el detalle: puede contener la dirección del destinatario.
            raise ErrorDeEnvio(type(exc).__name__) from None
