# SPDX-License-Identifier: AGPL-3.0-or-later
"""Manda UN mail de prueba con datos ficticios para verificar el SMTP.

Uso: ./run.sh probar-correo --destino <casilla>
Solo envía con MAIL_HABILITADO=true. Nunca imprime credenciales.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from domain.cotizaciones.entities import Mensaje
from domain.cotizaciones.exceptions import ErrorDeEnvio
from domain.cotizaciones.ports import CorreoGateway
from infrastructure.fastapi.app import construir_correo
from infrastructure.settings.config import Ajustes, cargar_ajustes

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def mensaje_de_prueba(destinatario: str, responder_a: str) -> Mensaje:
    """Mail con datos ficticios. No incluye configuración ni credenciales."""
    fecha = datetime.now(UTC).strftime("%d/%m/%Y %H:%M")
    texto = (
        f"Prueba de correo de MadyPack ({fecha} UTC).\n\n"
        "Datos ficticios: Ana Ficticia, ana@ejemplo.test.\n"
        "Si recibiste este mail, el envío por SMTP funciona.\n"
    )
    html = (
        '<!DOCTYPE html><html lang="es"><body style="font-family:Arial,sans-serif;">'
        "<h2>Prueba de correo de MadyPack</h2>"
        f"<p>Enviado el {fecha} UTC con datos ficticios.</p>"
        "<p>Si recibiste este mail, el envío por SMTP funciona.</p>"
        "</body></html>"
    )
    return Mensaje(
        destinatario=destinatario,
        asunto="Prueba de correo · MadyPack",
        texto=texto,
        html=html,
        responder_a=responder_a,
    )


def ejecutar_prueba(
    ajustes: Ajustes, destinatario: str, correo: CorreoGateway | None = None
) -> int:
    """Devuelve el código de salida: 0 enviado, 1 falló el envío, 2 uso incorrecto."""
    if not ajustes.mail_habilitado:
        print(
            "MAIL_HABILITADO=false: no se envía nada. Poné MAIL_HABILITADO=true en backend/.env "
            "y volvé a correr.",
            file=sys.stderr,
        )
        return 2
    if not _EMAIL.match(destinatario):
        print("El destino no parece una dirección de correo válida.", file=sys.stderr)
        return 2

    emisor = correo if correo is not None else construir_correo(ajustes)
    if emisor is None:
        print("No hay correo configurado.", file=sys.stderr)
        return 2
    responder_a = ajustes.mail_respuestas or ajustes.mail_remitente
    try:
        emisor.enviar(mensaje_de_prueba(destinatario, responder_a))
    except ErrorDeEnvio as exc:
        print(
            f"Falló el envío ({exc}). Revisá SMTP_HOST, SMTP_PUERTO y las credenciales "
            "en backend/.env.",
            file=sys.stderr,
        )
        return 1
    print(f"Mail de prueba enviado por SMTP a {ajustes.smtp_host}:{ajustes.smtp_puerto}.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Envía un mail de prueba por SMTP.")
    parser.add_argument("--destino", required=True, help="casilla que recibe la prueba")
    args = parser.parse_args(argv)
    return ejecutar_prueba(cargar_ajustes(), args.destino)


if __name__ == "__main__":
    raise SystemExit(main())
