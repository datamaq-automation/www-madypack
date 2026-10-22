"""Puertos: lo que la aplicación necesita del exterior. Los adaptadores los implementan."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from cotizaciones.application.modelos import EstadoConfirmacion, EstadoMail, Mensaje, Registro


class ErrorDeEnvio(Exception):
    """El correo no salió. No incluye datos personales."""


class RepositorioCotizaciones(Protocol):
    def guardar_si_nueva(self, registro: Registro) -> tuple[Registro, bool]:
        """Inserta si la clave no existe. Devuelve (registro guardado, True si se insertó)."""
        ...

    def actualizar_estado_mail(self, id: int, estado: EstadoMail) -> None: ...

    def actualizar_estado_confirmacion(self, id: int, estado: EstadoConfirmacion) -> None: ...

    def registrar_intento_y_contar(self, ip_hash: str, momento: datetime, desde: datetime) -> int:
        """Registra el intento y cuenta los de esa IP desde `desde`, en una sola operación
        atómica. Así varios procesos (workers) no pueden colarse por encima del límite."""
        ...


class Correo(Protocol):
    def enviar(self, mensaje: Mensaje) -> None:
        """Lanza ErrorDeEnvio si no se pudo entregar al servidor de correo."""
        ...


class Reloj(Protocol):
    def ahora(self) -> datetime:
        """Momento actual con zona horaria UTC."""
        ...
