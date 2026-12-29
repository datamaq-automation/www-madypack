# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/mappers/confirmacion.py
"""Reglas de aplicación del envío: tope diario de confirmaciones y errores de un solo correo."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from src.domain.cotizaciones.exceptions import ErrorDeEnvio
from src.domain.cotizaciones.ports import CotizacionesRepository

LIMITE_CONFIRMACIONES_POR_DIA = 3
VENTANA_CONFIRMACIONES = timedelta(hours=24)


def confirmacion_permitida(repo: CotizacionesRepository, email: str, ahora: datetime) -> bool:
    """True si esa dirección todavía no alcanzó el tope de confirmaciones de las últimas 24 h."""
    recientes = repo.contar_cotizaciones_de(email, ahora - VENTANA_CONFIRMACIONES)
    return recientes <= LIMITE_CONFIRMACIONES_POR_DIA


@contextmanager
def errores_de_un_correo() -> Iterator[None]:
    """Todo error al armar o enviar un correo es un ErrorDeEnvio de ese correo: los demás siguen.
    Solo lleva el tipo, porque el mensaje original puede tener datos personales."""
    try:
        yield
    except ErrorDeEnvio:
        raise
    except Exception as exc:
        raise ErrorDeEnvio(type(exc).__name__) from None
