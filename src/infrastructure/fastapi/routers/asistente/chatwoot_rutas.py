# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/chatwoot_rutas.py
"""Integración con Chatwoot del router del asistente: webhook de la bandeja y avisos al widget por
WebSocket (T9a: el aviso al widget sigue el atajo de WS; el polling lee la base compartida)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from src.adapters.asistente.gateways.chatwoot_http import evento_legible, verificar_token_webhook
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.ports import CanalChatwootGateway
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.fastapi.dependencies.trabajos import MAXIMO_RED, TrabajosEnHilos

log = logging.getLogger("asistente.api")

# Cada cuánto el WebSocket revisa la base compartida por mensajes nuevos (T9b). La notificación en
# memoria solo despierta el ciclo: el worker que atiende el webhook puede no ser el que tiene el WS.
INTERVALO_ENTREGA_WS_SEG = 1.0
MAXIMO_WS_POR_CONVERSACION = 5
MAXIMO_WS_EN_TOTAL = 100
MAXIMO_RECIBIDO_WS = 1024


def _para_el_widget(mensaje: MensajeOperador) -> dict[str, str]:
    salida = {"id": mensaje.id, "texto": mensaje.contenido}
    if mensaje.pasos:
        salida["pasos"] = mensaje.pasos
    return salida


async def _enviar_nuevos(
    websocket: WebSocket,
    chatwoot: CanalChatwootGateway | None,
    hilos: TrabajosEnHilos,
    id_: str,
    cursor: int,
) -> int:
    """Envía los mensajes de operador desde `cursor`, leídos de la base en un hilo."""
    if chatwoot is None:
        return cursor
    nuevos, siguiente = await hilos.ejecutar(lambda: chatwoot.mensajes_operador(id_, desde=cursor))
    for mensaje in nuevos:
        await websocket.send_json(_para_el_widget(mensaje))
    return siguiente


async def _esperar_cierre(websocket: WebSocket) -> None:
    while (mensaje := await websocket.receive())["type"] != "websocket.disconnect":
        if len(mensaje.get("text") or mensaje.get("bytes") or "") > MAXIMO_RECIBIDO_WS:
            await websocket.close(code=1009)
            return


async def _mientras_siga_conectado(
    websocket: WebSocket, entregar: Callable[[], Coroutine[Any, Any, None]]
) -> None:
    async with anyio.create_task_group() as grupo:

        async def vigilar() -> None:
            await _esperar_cierre(websocket)
            grupo.cancel_scope.cancel()

        grupo.start_soon(vigilar)
        try:
            await entregar()
        except WebSocketDisconnect:
            grupo.cancel_scope.cancel()


def _existe(conversar: Conversar, chatwoot: CanalChatwootGateway | None, id_: str) -> bool:
    if conversar.estado_actual(id_) is not None:
        return True
    return chatwoot is not None and chatwoot.estado.remota_de(id_) is not None


class NotificadorWs:
    """Cola en memoria por sesión para empujar mensajes de operador vía WebSocket.

    `notificar` se puede llamar desde cualquier hilo: asyncio.Queue no lo admite, así que cada aviso
    entra a la cola en el bucle de eventos del WebSocket que la espera."""

    def __init__(self) -> None:
        self._colas: dict[str, dict[asyncio.Queue[dict[str, str]], asyncio.AbstractEventLoop]] = {}
        self._cerrojo = threading.Lock()

    def suscribir(self, sesion_id: str) -> asyncio.Queue[dict[str, str]]:
        cola: asyncio.Queue[dict[str, str]] = asyncio.Queue()
        bucle = asyncio.get_running_loop()
        with self._cerrojo:
            self._colas.setdefault(sesion_id, {})[cola] = bucle
        return cola

    def completa(self, sesion_id: str) -> bool:
        with self._cerrojo:
            en_total = sum(len(colas) for colas in self._colas.values())
            de_la_sesion = len(self._colas.get(sesion_id, {}))
        if en_total >= MAXIMO_WS_EN_TOTAL:
            log.warning("asistente ws sin lugar conexiones=%d", en_total)
            return True
        return de_la_sesion >= MAXIMO_WS_POR_CONVERSACION

    def desuscribir(self, sesion_id: str, cola: asyncio.Queue[dict[str, str]]) -> None:
        with self._cerrojo:
            colas = self._colas.get(sesion_id, {})
            colas.pop(cola, None)
            if not colas:
                self._colas.pop(sesion_id, None)

    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None:
        with self._cerrojo:
            destinos = list(self._colas.get(sesion_id, {}).items())
        for cola, bucle in destinos:
            # Bucle ya cerrado: el WebSocket no está; el mensaje queda en la base.
            with contextlib.suppress(RuntimeError):
                bucle.call_soon_threadsafe(cola.put_nowait, payload)


def registrar_rutas_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwootGateway | None,
    secreto_webhook: str,
    notificador: NotificadorWs,
    conversar: Conversar | None = None,
) -> None:
    lecturas = TrabajosEnHilos(MAXIMO_RED)

    @router.get("/conversaciones/{id_}/mensajes")
    def listar_mensajes(id_: str, desde: Annotated[int, Query(ge=0)] = 0) -> JSONResponse:
        if chatwoot is None:
            return JSONResponse({"ok": True, "mensajes": [], "siguiente": 0})
        nuevos, siguiente = chatwoot.mensajes_operador(id_, desde=desde)
        return JSONResponse(
            {
                "ok": True,
                "mensajes": [_para_el_widget(m) for m in nuevos],
                "siguiente": siguiente,
            }
        )

    @router.websocket("/conversaciones/{id_}/ws")
    async def websocket_mensajes(websocket: WebSocket, id_: str, desde: int = 0) -> None:
        if conversar is not None and not await lecturas.ejecutar(
            lambda: _existe(conversar, chatwoot, id_)
        ):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        if notificador.completa(id_):
            await websocket.close(code=1013)
            return
        log.info("asistente ws conectado sesion=%s desde=%d", id_[:8], max(0, desde))
        cola = notificador.suscribir(id_)

        async def entregar() -> None:
            cursor = await _enviar_nuevos(websocket, chatwoot, lecturas, id_, max(0, desde))
            while True:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(cola.get(), timeout=INTERVALO_ENTREGA_WS_SEG)
                cursor = await _enviar_nuevos(websocket, chatwoot, lecturas, id_, cursor)

        try:
            await _mientras_siga_conectado(websocket, entregar)
        finally:
            notificador.desuscribir(id_, cola)
            log.info("asistente ws desconectado sesion=%s", id_[:8])

    registrar_webhook_chatwoot(router, chatwoot, secreto_webhook, notificador)


def registrar_webhook_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwootGateway | None,
    secreto_webhook: str,
    notificador: NotificadorWs,
) -> None:
    # Cerrado por defecto: sin CHATWOOT_WEBHOOK_SECRET la ruta no se monta (404) y el
    # arranque deja un error en el log.
    if not secreto_webhook:
        if chatwoot is not None:
            log.error(
                "asistente chatwoot activo sin CHATWOOT_WEBHOOK_SECRET: el webhook "
                "/api/asistente/webhook/chatwoot/<token> no se monta; configurá el secreto"
            )
        return

    # Aparte de las lecturas: una escritura que espera la base no les quita lugar.
    escrituras = TrabajosEnHilos(MAXIMO_RED)

    @router.post("/webhook/chatwoot/{token}")
    async def webhook_chatwoot(token: str, request: Request) -> JSONResponse:
        if not verificar_token_webhook(token, secreto_webhook):
            log.warning("asistente webhook token invalido")
            return JSONResponse({"ok": False}, status_code=401)
        cuerpo = await request.body()
        return await _procesar_webhook_chatwoot(cuerpo, chatwoot, notificador, escrituras)


def _extraer_mensaje_operador(cuerpo: bytes) -> tuple[str, str, str] | None:
    evento = json.loads(cuerpo.decode("utf-8"))
    if not evento_legible(evento):
        log.warning("asistente webhook bandeja: evento con formato inesperado, se ignora")
        return None
    remota_id = str((evento.get("conversation") or {}).get("id", ""))
    contenido = str(evento.get("content") or "").strip()
    remitente = str((evento.get("sender") or {}).get("type", ""))
    if (
        evento.get("event") != "message_created"
        or evento.get("message_type") != "outgoing"
        or remitente != "user"
        or not remota_id
        or not contenido
    ):
        return None
    return remota_id, contenido, str(evento.get("id", ""))


async def _procesar_webhook_chatwoot(
    cuerpo: bytes,
    chatwoot: CanalChatwootGateway | None,
    notificador: NotificadorWs,
    escrituras: TrabajosEnHilos,
) -> JSONResponse:
    if chatwoot is None:
        return JSONResponse({"ok": True, "registrado": False})
    try:
        datos = _extraer_mensaje_operador(cuerpo)
    except (ValueError, RecursionError):
        return JSONResponse({"ok": False}, status_code=400)
    if datos is None:
        log.info("asistente webhook bandeja sin mensaje de operador conversacion=-")
        return JSONResponse({"ok": True, "registrado": False})
    remota_id, contenido, mensaje_id = datos
    # Los de una misma conversación van de a uno: se guardan en el orden en que llegaron.
    sesion_id = await escrituras.ejecutar(
        lambda: chatwoot.registrar_mensaje_operador(remota_id, contenido, mensaje_id=mensaje_id),
        clave=remota_id,
    )
    # Sin contenido: solo la correlación conversacion (Chatwoot) ↔ sesion (widget).
    log.info(
        "asistente webhook bandeja registrado=%s conversacion=%s sesion=%s",
        sesion_id is not None,
        remota_id,
        sesion_id[:8] if sesion_id else "-",
    )
    if sesion_id is not None:
        notificador.notificar(sesion_id, {"id": mensaje_id, "texto": contenido})
    return JSONResponse({"ok": True, "registrado": sesion_id is not None})
