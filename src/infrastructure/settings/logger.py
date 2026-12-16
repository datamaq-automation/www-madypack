# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuración centralizada de logging a partir de `Ajustes`."""

from __future__ import annotations

import contextvars
import logging
from typing import Final

REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
FORMATO_LOG: Final = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
_NIVELES_VALIDOS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class FiltroRequestId(logging.Filter):
    """Inyecta `request_id` del contexto actual en cada registro de log."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = REQUEST_ID.get()
        return True


class FiltroPollingAsistente(logging.Filter):
    """Silencia del access log el polling 200 repetitivo de mensajes de operador."""

    def filter(self, record: logging.LogRecord) -> bool:
        mensaje = record.getMessage()
        return not (
            '"GET /api/asistente/conversaciones/' in mensaje
            and "/mensajes" in mensaje
            and " 200" in mensaje
        )


def resolver_nivel(nivel: str) -> int:
    """Convierte el nombre de nivel (case-insensitive) a constante de `logging`."""
    nombre = nivel.strip().upper()
    if nombre not in _NIVELES_VALIDOS:
        return logging.INFO
    return int(getattr(logging, nombre))


def configurar_logging(nivel: str = "INFO") -> None:
    """Inicializa el logging raíz de la aplicación con el formato estándar."""
    logging.basicConfig(level=resolver_nivel(nivel), format=FORMATO_LOG)
    filtro = FiltroRequestId()
    for manejador in logging.getLogger().handlers:
        if not any(isinstance(f, FiltroRequestId) for f in manejador.filters):
            manejador.addFilter(filtro)
    acceso = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, FiltroPollingAsistente) for f in acceso.filters):
        acceso.addFilter(FiltroPollingAsistente())
