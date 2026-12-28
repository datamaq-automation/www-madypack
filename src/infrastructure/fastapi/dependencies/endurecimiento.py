# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/endurecimiento.py
"""Endurecimiento de la API: tamaño del cuerpo y cabeceras de seguridad.

Decisiones técnicas tomadas aquí:
- El límite de cuerpo (64 KB) es constante, no configurable: el formulario más grande (1000
  caracteres de comentarios más campos) cabe holgado, y no hay razón operativa para cambiarlo.
- El límite se aplica en ASGI y no en la ruta: corta también los cuerpos chunked (sin Content-
  Length), contando bytes mientras se leen.
- Cache-Control: no-store solo en /api/*: son las respuestas con datos del formulario.
- Las cabeceras de seguridad del borde (nosniff, Referrer-Policy, X-Frame-Options, Permissions-
  Policy, X-Robots-Tag) NO las pone el backend: las pone el vhost de Apache, que es lo único
  alcanzable desde afuera (el backend escucha en loopback). Si las pusieran los dos, Apache y el
  backend, las respuestas salen con la cabecera repetida. Opciones evaluadas: (a) el backend no
  las pone (elegida: simple, no depende de un cambio de vhost y el borde público ya las tiene);
  (b) Apache borra la cabecera del backend antes de ponerla (exige una regla de vhost más, frágil
  con otros módulos); (c) una variable para apagarlas detrás de Apache (un interruptor más que hay
  que recordar).
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import MutableMapping
from typing import Any

from src.infrastructure.settings.logger import REQUEST_ID
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_CUERPO_BYTES = 64 * 1024
MAX_CUERPO_LOGO_BYTES = 5 * 1024 * 1024 + 64 * 1024
MAX_CAMPOS = 60
MAX_PARTE_BYTES = 16 * 1024

Mensaje = MutableMapping[str, Any]


async def _responder_json(send: Send, codigo: int, cuerpo: dict[str, Any]) -> None:
    datos = json.dumps(cuerpo).encode()
    await send(
        {
            "type": "http.response.start",
            "status": codigo,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(datos)).encode()),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": datos})


class LimiteCuerpo:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_CUERPO_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limite = (
            MAX_CUERPO_LOGO_BYTES
            if scope.get("path") == "/api/asistente/vista-previa-logo"
            else self.max_bytes
        )
        rechazo = self._rechazo_por_cabecera(scope, limite)
        if rechazo is not None:
            await _responder_json(send, *rechazo)
            return
        # Se lee el cuerpo completo (tope MAX_CUERPO_BYTES) antes de llamar a la app. Así un
        # cuerpo chunked grande responde 413 antes de que nadie lo procese.
        datos = await self._leer_cuerpo(receive, limite)
        if datos is None:
            await _responder_json(send, 413, {"ok": False, "errores": ["cuerpo"]})
            return
        await self.app(scope, _receive_repetido(datos, receive), send)

    def _rechazo_por_cabecera(
        self, scope: Scope, limite: int
    ) -> tuple[int, dict[str, object]] | None:
        for nombre, valor in scope.get("headers", []):
            if nombre != b"content-length":
                continue
            try:
                tamano = int(valor)
            except ValueError:
                return 400, {"ok": False, "errores": ["cabecera"]}
            if tamano > limite:
                return 413, {"ok": False, "errores": ["cuerpo"]}
        return None

    async def _leer_cuerpo(self, receive: Receive, limite: int) -> bytes | None:
        """El cuerpo completo, o None si supera el tope. Una desconexión corta la lectura."""
        partes: list[bytes] = []
        total = 0
        while True:
            mensaje = await receive()
            if mensaje["type"] != "http.request":
                break  # desconexión del cliente: se deja que la app lo vea
            trozo = bytes(mensaje.get("body", b""))
            total += len(trozo)
            if total > limite:
                return None
            partes.append(trozo)
            if not mensaje.get("more_body", False):
                break
        return b"".join(partes)


def _receive_repetido(datos: bytes, receive: Receive) -> Receive:
    """Entrega el cuerpo ya leído una vez; después, el canal real (su próxima señal es la
    desconexión). Un http.disconnect aquí cortaría la respuesta de FileResponse."""
    entregado = False

    async def receive_repetido() -> Mensaje:
        nonlocal entregado
        if not entregado:
            entregado = True
            return {"type": "http.request", "body": datos, "more_body": False}
        return await receive()

    return receive_repetido


class NoGuardarEnCache:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ruta = str(scope.get("path", ""))
        con_datos = ruta.startswith("/api")
        if not con_datos:
            await self.app(scope, receive, send)
            return

        async def send_no_store(mensaje: Mensaje) -> None:
            if mensaje["type"] == "http.response.start":
                cabeceras = list(mensaje.get("headers", []))
                cabeceras.append((b"cache-control", b"no-store"))
                mensaje = {**mensaje, "headers": cabeceras}
            await send(mensaje)

        await self.app(scope, receive, send_no_store)


_RE_REQUEST_ID = re.compile(rb"^[A-Za-z0-9._-]{4,64}$")


class RequestIdMiddleware:
    """Asigna y propaga un `request_id` por petición HTTP (#206)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        req_id = ""
        for clave, valor in scope.get("headers", []):
            if clave.lower() == b"x-request-id" and _RE_REQUEST_ID.match(valor):
                req_id = valor.decode("ascii")
                break
        if not req_id:
            req_id = uuid.uuid4().hex[:12]
        token = REQUEST_ID.set(req_id)

        async def send_con_id(mensaje: Mensaje) -> None:
            if mensaje["type"] == "http.response.start":
                cabeceras = list(mensaje.get("headers", []))
                cabeceras.append((b"x-request-id", req_id.encode("ascii")))
                mensaje = {**mensaje, "headers": cabeceras}
            await send(mensaje)

        try:
            await self.app(scope, receive, send_con_id)
        finally:
            REQUEST_ID.reset(token)
