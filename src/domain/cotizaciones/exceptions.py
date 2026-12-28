# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/cotizaciones/exceptions.py
"""Excepciones de cotizaciones."""

from __future__ import annotations


class ConflictoDeCuerpo(ValueError):
    """La clave externa ya existe con otro cuerpo."""


class ErroresDeValidacion(Exception):
    """Lista de campos inválidos. El nombre de cada campo coincide con el `name` del HTML."""

    def __init__(self, campos: list[str]) -> None:
        super().__init__(f"campos inválidos: {', '.join(campos)}")
        self.campos = sorted(set(campos))


class ErrorDeEnvio(Exception):
    """El correo no salió. No incluye datos personales.

    `tipo` es el nombre de la excepción original (p. ej. "SMTPAuthenticationError").
    `codigo` es el código de respuesta SMTP, si el servidor respondió con uno.
    `detalle` es el texto de la respuesta SMTP, sin direcciones de correo (lo limpia el adaptador).
    """

    def __init__(self, tipo: str, codigo: int | None = None, detalle: str = "") -> None:
        super().__init__(tipo)
        self.tipo = tipo
        self.codigo = codigo
        self.detalle = detalle


class CanalSinEstrategia(LookupError):
    """No hay estrategia registrada para ese canal."""
