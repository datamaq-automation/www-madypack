"""Endurecimiento de la API: tamaño del cuerpo y cabeceras de seguridad.

Decisiones técnicas tomadas aquí:
- El límite de cuerpo (64 KB) es constante, no configurable: el formulario más grande (1000
  caracteres de comentarios más campos) cabe holgado, y no hay razón operativa para cambiarlo.
- El límite se aplica en ASGI y no en la ruta: corta también los cuerpos chunked (sin Content-
  Length), contando bytes mientras se leen.
- Cache-Control: no-store solo en /api/* y /enviar.php: son las respuestas con datos del
  formulario.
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
from collections.abc import MutableMapping
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

MAX_CUERPO_BYTES = 64 * 1024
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
        for nombre, valor in scope.get("headers", []):
            if nombre == b"content-length":
                try:
                    tamano = int(valor)
                except ValueError:
                    await _responder_json(send, 400, {"ok": False, "errores": ["cabecera"]})
                    return
                if tamano > self.max_bytes:
                    await _responder_json(send, 413, {"ok": False, "errores": ["cuerpo"]})
                    return

        # Se lee el cuerpo completo (tope MAX_CUERPO_BYTES) antes de llamar a la app. Así un
        # cuerpo chunked grande responde 413 antes de que nadie lo procese.
        partes: list[bytes] = []
        total = 0
        while True:
            mensaje = await receive()
            if mensaje["type"] != "http.request":
                break  # desconexión del cliente: se deja que la app lo vea
            trozo = bytes(mensaje.get("body", b""))
            total += len(trozo)
            if total > self.max_bytes:
                await _responder_json(send, 413, {"ok": False, "errores": ["cuerpo"]})
                return
            partes.append(trozo)
            if not mensaje.get("more_body", False):
                break
        datos = b"".join(partes)
        entregado = False

        async def receive_repetido() -> Mensaje:
            # Una vez entregado el cuerpo, el canal real sigue: su próxima señal es la desconexión.
            # (Devolver un http.disconnect aquí haría que FileResponse corte la respuesta.)
            nonlocal entregado
            if not entregado:
                entregado = True
                return {"type": "http.request", "body": datos, "more_body": False}
            return await receive()

        await self.app(scope, receive_repetido, send)


class NoGuardarEnCache:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ruta = str(scope.get("path", ""))
        con_datos = ruta.startswith("/api") or ruta == "/enviar.php"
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
