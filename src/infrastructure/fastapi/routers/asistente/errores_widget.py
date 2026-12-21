# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/errores_widget.py
"""Reporte de errores técnicos del widget (T8d): POST /api/asistente/errores.

Sin token ni IP registrada, y sin datos personales: el modelo solo acepta tipo, versión y marca de
tiempo; cualquier otro campo (texto del chat, ids del visitante) responde 422. Límite de frecuencia
global en el servidor (ventana deslizante): sobre el límite responde 429 y no registra nada.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger("asistente.widget")

MAXIMO_POR_VENTANA = 60
VENTANA_SEG = 60.0


class ReporteError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tipo: Literal["envio_fallido", "websocket_caido", "respuesta_inesperada"]
    version: str = Field(min_length=1, max_length=40)
    ts: int = Field(ge=0)


class _LimiteFrecuencia:
    def __init__(self, maximo: int, ventana: float, reloj: Callable[[], float]) -> None:
        self._maximo, self._ventana, self._reloj = maximo, ventana, reloj
        self._marcas: deque[float] = deque()
        self._lock = threading.Lock()

    def admitir(self) -> bool:
        ahora = self._reloj()
        with self._lock:
            while self._marcas and ahora - self._marcas[0] >= self._ventana:
                self._marcas.popleft()
            if len(self._marcas) >= self._maximo:
                return False
            self._marcas.append(ahora)
            return True


def registrar_ruta_errores(
    router: APIRouter, *, reloj: Callable[[], float] = time.monotonic
) -> None:
    limite = _LimiteFrecuencia(MAXIMO_POR_VENTANA, VENTANA_SEG, reloj)

    @router.post("/errores")
    def errores(reporte: ReporteError) -> JSONResponse:
        if not limite.admitir():
            return JSONResponse({"ok": False}, status_code=429)
        log.warning("asistente widget error tipo=%s version=%s", reporte.tipo, reporte.version)
        return JSONResponse({"ok": True}, status_code=202)
