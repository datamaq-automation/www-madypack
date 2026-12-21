# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/settings/logger.py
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


def _enmascarar(valor: object) -> object:
    """Enmascara el token si el valor lo contiene (httpx pasa la URL como objeto, no como str).
    Si no lo contiene, devuelve el valor original sin cambios."""
    if valor is None or isinstance(valor, int | float):
        return valor
    texto = str(valor)
    return _RUTA_WEBHOOK_TOKEN.sub(r"\1***", texto) if _RUTA_WEBHOOK_TOKEN.search(texto) else valor


class FiltroTokenWebhook(logging.Filter):
    """Reemplaza el token de la ruta del webhook de Chatwoot por «***» antes de escribir.

    uvicorn.access escribe la ruta completa en `args` (una tupla de 5 valores que su formateador
    desempaqueta): se enmascara cada valor sin cambiar la forma de `args`. Los logs de la app
    traen el texto ya armado en `msg`: se enmascara ahí solo si no hay `args`.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args:
            record.args = tuple(_enmascarar(valor) for valor in record.args)
        elif isinstance(record.msg, str):
            record.msg = _enmascarar(record.msg)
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
