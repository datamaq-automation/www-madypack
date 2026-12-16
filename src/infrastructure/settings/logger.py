# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuración centralizada de logging a partir de `Ajustes`."""

from __future__ import annotations

import contextvars
import logging
import re
from typing import Final

REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
FORMATO_LOG: Final = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
_NIVELES_VALIDOS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
# El token del webhook de Chatwoot va en la ruta: nunca debe quedar en un log.
_RUTA_WEBHOOK_TOKEN: Final = re.compile(r"(/api/asistente/webhook/chatwoot/)[^\s\"?]+")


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


class FiltroTokenWebhook(logging.Filter):
    """Reemplaza el token de la ruta del webhook de Chatwoot por «***» antes de escribir.

    uvicorn.access escribe la ruta completa; el resto de los logs de la app no la incluyen.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        mensaje = record.getMessage()
        if _RUTA_WEBHOOK_TOKEN.search(mensaje):
            record.msg = _RUTA_WEBHOOK_TOKEN.sub(r"\1***", mensaje)
            record.args = ()
        return True


def resolver_nivel(nivel: str) -> int:
    """Convierte el nombre de nivel (case-insensitive) a constante de `logging`."""
    nombre = nivel.strip().upper()
    if nombre not in _NIVELES_VALIDOS:
        return logging.INFO
    return int(getattr(logging, nombre))


def _agregar_filtro_una_vez(
    destino: logging.Logger | logging.Handler, filtro: logging.Filter
) -> None:
    if not any(type(f) is type(filtro) for f in destino.filters):
        destino.addFilter(filtro)


def configurar_logging(nivel: str = "INFO") -> None:
    """Inicializa el logging raíz de la aplicación con el formato estándar."""
    logging.basicConfig(level=resolver_nivel(nivel), format=FORMATO_LOG)
    for manejador in logging.getLogger().handlers:
        _agregar_filtro_una_vez(manejador, FiltroRequestId())
        _agregar_filtro_una_vez(manejador, FiltroTokenWebhook())
    acceso = logging.getLogger("uvicorn.access")
    _agregar_filtro_una_vez(acceso, FiltroPollingAsistente())
    _agregar_filtro_una_vez(acceso, FiltroTokenWebhook())
