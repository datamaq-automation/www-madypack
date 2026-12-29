# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/correo/smtp.py
"""Correo por SMTP. Solo se usa si MAIL_HABILITADO=true. Nunca loguea contenido ni direcciones."""

from __future__ import annotations

import re
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any

from src.domain.cotizaciones.entities import Mensaje
from src.domain.cotizaciones.exceptions import ErrorDeEnvio


class CorreoSmtpGateway:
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
        try:
            cabecera = self._armar(mensaje)
            with self._fabrica(self._host, self._puerto, timeout=self._timeout) as conexion:
                if self._starttls:
                    conexion.ehlo()
                    conexion.starttls(context=ssl.create_default_context())
                    conexion.ehlo()
                if self._usuario:
                    conexion.login(self._usuario, self._contrasena)
                conexion.send_message(cabecera)
        except smtplib.SMTPResponseException as exc:
            # Código y texto de la respuesta del servidor. El texto puede repetir una dirección:
            # se quitan antes de salir de este adaptador.
            raise ErrorDeEnvio(
                type(exc).__name__, exc.smtp_code, _sin_direcciones(exc.smtp_error)
            ) from None
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            # ValueError: un dato que no entra en un correo. Falla este, no todo el reenvío.
            # Solo el tipo: el mensaje original puede contener la dirección del destinatario.
            raise ErrorDeEnvio(type(exc).__name__) from None

    def _armar(self, mensaje: Mensaje) -> EmailMessage:
        correo = EmailMessage()
        # En un solo renglón: con un salto de línea, la cabecera se rechaza y el correo no sale.
        correo["Subject"] = " ".join(mensaje.asunto.split())
        correo["From"] = f"MadyPack <{self._remitente}>"
        correo["To"] = mensaje.destinatario
        # Una consulta puede venir sin e-mail o con uno mal escrito: sale igual, sin «Responder a».
        if _UNA_DIRECCION.fullmatch(mensaje.responder_a):
            correo["Reply-To"] = mensaje.responder_a
        correo.set_content(mensaje.texto)
        correo.add_alternative(mensaje.html, subtype="html")
        return correo


_DIRECCION = re.compile(r"[^\s<>\"',;:()]+@[^\s<>\"',;:()]+")
_LARGO_MAXIMO_DETALLE = 200
# Una sola dirección, en ASCII: el resto no todos los servidores lo aceptan.
_UNA_DIRECCION = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", re.ASCII)


def _sin_direcciones(texto: bytes | str) -> str:
    """Texto de una respuesta SMTP sin direcciones de correo y acotado en largo."""
    bruto = texto.decode("utf-8", errors="replace") if isinstance(texto, bytes) else texto
    return _DIRECCION.sub("dirección", bruto)[:_LARGO_MAXIMO_DETALLE]
