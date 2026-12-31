# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/vigencia.py
"""Vencimiento de conversaciones inactivas.

Una conversación vencida se trata como inexistente: se le cambia el identificador del pedido por
uno que no existe y cada ruta contesta como ya contesta en ese caso.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta

from src.infrastructure.sqlite.repositories.vigencia import ActividadSQLite
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_RUTA = re.compile(r"^(/api/asistente/conversaciones/)([^/]+)(/(?:mensajes|contacto|audio|ws))$")
_INEXISTENTE = "vencida"  # los identificadores reales tienen 22 caracteres
REVISION_WS_SEG = 60.0
log = logging.getLogger("asistente")


class VencimientoConversaciones:
    def __init__(
        self,
        app: ASGIApp,
        actividad: ActividadSQLite,
        plazo: timedelta,
        ahora: Callable[[], datetime],
        revision_ws_seg: float = REVISION_WS_SEG,
    ) -> None:
        self.app = app
        self._actividad = actividad
        self._plazo = plazo
        self._ahora = ahora
        self._revision = revision_ws_seg

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        ruta = _RUTA.match(scope.get("path", "")) if scope["type"] != "lifespan" else None
        if ruta is None:
            await self.app(scope, receive, send)
            return
        inicio, id_, fin = ruta.groups()
        vencida = await self._vencida(id_)
        if vencida and fin == "/mensajes" and scope.get("method") == "GET":
            # La consulta periódica tiene que enterarse: con 200 y vacío seguía para siempre.
            await JSONResponse({"ok": False, "mensajes": []}, status_code=404)(scope, receive, send)
        elif vencida:
            path = inicio + _INEXISTENTE + fin
            await self.app({**scope, "path": path, "raw_path": path.encode()}, receive, send)
        elif scope["type"] == "websocket":
            await self._hasta_que_venza(id_, scope, receive, send)
        elif scope["method"] == "POST":
            await self.app(scope, receive, self._anotar_al_responder(id_, send))
        else:
            await self.app(scope, receive, send)

    async def _vencida(self, id_: str) -> bool:
        try:
            ultima = await run_in_threadpool(self._actividad.ultima, id_)
        except (sqlite3.Error, ValueError) as exc:
            log.warning("asistente vigencia sin comprobar: %s", type(exc).__name__)
            return False
        return ultima is not None and self._ahora() - ultima > self._plazo

    def _anotar_al_responder(self, id_: str, send: Send) -> Send:
        async def enviar(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start" and mensaje["status"] < 300:
                try:
                    await run_in_threadpool(self._actividad.tocar, id_, self._ahora())
                except sqlite3.Error as exc:
                    log.warning("asistente vigencia sin anotar: %s", type(exc).__name__)
            await send(mensaje)

        return enviar

    async def _hasta_que_venza(self, id_: str, scope: Scope, receive: Receive, send: Send) -> None:
        conexion = asyncio.ensure_future(self.app(scope, receive, send))
        while not (await asyncio.wait({conexion}, timeout=self._revision))[0]:
            if await self._vencida(id_):
                conexion.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await conexion
                await send({"type": "websocket.close", "code": 1000})
                return
        conexion.result()
