# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos de servicios externos de cotizaciones: correo, reseñas, verificación humana y despachador."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Protocol

from domain.cotizaciones.entities import Mensaje
from domain.cotizaciones.value_objects import Resenas


class CorreoGateway(Protocol):
    def enviar(self, mensaje: Mensaje) -> None:
        """Lanza ErrorDeEnvio si no se pudo entregar al servidor de correo."""
        ...


class DespachadorGateway(Protocol):
    """Ejecuta un trabajo fuera del camino de la respuesta (los envíos de mail). Sin hilos: se
    llama con el trabajo y vuelve de inmediato. Quien lo implementa decide dónde corre."""

    def despachar(self, trabajo: Callable[[], None]) -> None: ...


class FuenteResenasGateway(Protocol):
    def obtener(self) -> Resenas:
        """Reseñas públicas para la web. Nunca lanza: sin datos devuelve `Resenas.vacia()`."""
        ...


class TurnstileGateway(Protocol):
    def verificar(self, token: str, ip: str) -> Literal["valido", "invalido", "no_disponible"]:
        """Comprueba que quien envía el formulario es una persona. Nunca lanza.
        "no_disponible": no se pudo decidir (el servicio externo no respondió)."""
        ...
