# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/settings/logger.py
"""Configuración centralizada de logging a partir de `Ajustes`."""

from __future__ import annotations

import contextvars
import logging
import re
import sys
from typing import Final

REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
FORMATO_LOG: Final = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
FORMATO_DEV: Final = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
_NIVELES_VALIDOS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
# El token del webhook de Chatwoot va en la ruta: nunca debe quedar en un log.
_RUTA_WEBHOOK_TOKEN: Final = re.compile(r"(/api/asistente/webhook/chatwoot/)[^\s\"?]+")
_KV_RE: Final = re.compile(r"\b([a-z_]+)=([^\s]+)")
_ANSI_RESET: Final = "\033[0m"
_ANSI_DIM: Final = "\033[2m"
_ANSI_CYAN: Final = "\033[36m"
_ANSI_NIVEL: Final[dict[int, str]] = {
    logging.DEBUG: "\033[34m",
    logging.INFO: "\033[32m",
    logging.WARNING: "\033[33m",
    logging.ERROR: "\033[31m",
    logging.CRITICAL: "\033[1;31m",
}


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


class FiltroAssetsDev(logging.Filter):
    """Silencia del access log en dev las peticiones 200/304 a /assets/."""

    def filter(self, record: logging.LogRecord) -> bool:
        mensaje = record.getMessage()
        return not ('"GET /assets/' in mensaje and (" 200" in mensaje or " 304" in mensaje))


class FormateadorConsolaDev(logging.Formatter):
    """Formateador compacto con ANSI (solo TTY en dev): hora corta, nivel y clave=valor."""

    def __init__(self, *, usar_color: bool = True) -> None:
        super().__init__(fmt=FORMATO_DEV, datefmt="%H:%M:%S")
        self._usar_color = usar_color

    def format(self, record: logging.LogRecord) -> str:
        req_id = str(getattr(record, "request_id", REQUEST_ID.get()))
        record.message = record.getMessage()
        copia = logging.makeLogRecord(record.__dict__)
        nivel_pad = copia.levelname.ljust(7)
        nombre_pad = copia.name[:15].ljust(15)
        req_pad = req_id[:12].ljust(12)
        copia.name = nombre_pad
        if not self._usar_color:
            copia.levelname = nivel_pad
            copia.__dict__["request_id"] = req_pad
            return super().format(copia)
        color = _ANSI_NIVEL.get(copia.levelno, "")
        copia.levelname = f"{color}{nivel_pad}{_ANSI_RESET}"
        copia.__dict__["request_id"] = f"{_ANSI_DIM}{req_pad}{_ANSI_RESET}"
        mensaje = copia.getMessage()
        copia.msg = _KV_RE.sub(rf"{_ANSI_CYAN}\1={_ANSI_RESET}\2", mensaje)
        copia.args = None
        return super().format(copia)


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


def _aplicar_formateador_consola(destino: logging.Logger, formateador: logging.Formatter) -> None:
    for manejador in destino.handlers:
        _agregar_filtro_una_vez(manejador, FiltroRequestId())
        _agregar_filtro_una_vez(manejador, FiltroTokenWebhook())
        manejador.setFormatter(formateador)


def configurar_logging(
    nivel: str = "INFO",
    *,
    entorno: str = "prod",
    silenciar_assets: bool = False,
    stream_tty: bool | None = None,
) -> None:
    """Inicializa el logging raíz y unifica Uvicorn; en dev/TTY usa formato compacto ANSI."""
    logging.basicConfig(level=resolver_nivel(nivel), format=FORMATO_LOG)
    raiz = logging.getLogger()
    for manejador in raiz.handlers:
        _agregar_filtro_una_vez(manejador, FiltroRequestId())
        _agregar_filtro_una_vez(manejador, FiltroTokenWebhook())

    es_dev = entorno.strip().lower() == "dev"
    if es_dev:
        tty = sys.stderr.isatty() if stream_tty is None else stream_tty
        formateador = FormateadorConsolaDev(usar_color=tty)
        for manejador in raiz.handlers:
            manejador.setFormatter(formateador)
        for nombre_uvicorn in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            _aplicar_formateador_consola(logging.getLogger(nombre_uvicorn), formateador)

    acceso = logging.getLogger("uvicorn.access")
    _agregar_filtro_una_vez(acceso, FiltroPollingAsistente())
    _agregar_filtro_una_vez(acceso, FiltroTokenWebhook())
    if silenciar_assets:
        _agregar_filtro_una_vez(acceso, FiltroAssetsDev())
