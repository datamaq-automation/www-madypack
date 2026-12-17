# SPDX-License-Identifier: AGPL-3.0-or-later
"""Integración con Chatwoot del router del asistente: webhook de la bandeja y avisos al widget por
WebSocket (T9a: el aviso al widget sigue el atajo de WS; el polling lee la base compartida)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from adapters.asistente.gateways.chatwoot_http import verificar_token_webhook
from application.asistente.gateways.chatwoot import CanalChatwoot

log = logging.getLogger("asistente.api")

# Cada cuánto el WebSocket revisa la base compartida por mensajes nuevos (T9b). La notificación en
# memoria solo despierta el ciclo: el worker que atiende el webhook puede no ser el que tiene el WS.
INTERVALO_ENTREGA_WS_SEG = 1.0


async def _enviar_nuevos(
    websocket: WebSocket, chatwoot: CanalChatwoot | None, id_: str, cursor: int
) -> int:
    """Envía los mensajes de operador desde `cursor`, leídos de la base."""
    if chatwoot is None:
        return cursor
    nuevos, siguiente = chatwoot.mensajes_operador(id_, desde=cursor)
    for mensaje in nuevos:
        await websocket.send_json({"id": mensaje.id, "texto": mensaje.contenido})
    return siguiente


class NotificadorWs:
    """Cola en memoria por sesión para empujar mensajes de operador vía WebSocket."""

    def __init__(self) -> None:
        self._colas: dict[str, set[asyncio.Queue[dict[str, str]]]] = {}

    def suscribir(self, sesion_id: str) -> asyncio.Queue[dict[str, str]]:
        cola: asyncio.Queue[dict[str, str]] = asyncio.Queue()
        self._colas.setdefault(sesion_id, set()).add(cola)
        return cola

    def desuscribir(self, sesion_id: str, cola: asyncio.Queue[dict[str, str]]) -> None:
        colas = self._colas.get(sesion_id)
        if colas is None:
            return
        colas.discard(cola)
        if not colas:
            self._colas.pop(sesion_id, None)

    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None:
        for cola in self._colas.get(sesion_id, ()):
            cola.put_nowait(payload)


def registrar_rutas_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwoot | None,
    secreto_webhook: str,
    notificador: NotificadorWs,
    websocket_habilitado: bool,
) -> None:
    @router.get("/conversaciones/{id_}/mensajes")
    def listar_mensajes(id_: str, desde: Annotated[int, Query(ge=0)] = 0) -> JSONResponse:
        if chatwoot is None:
            return JSONResponse({"ok": True, "mensajes": [], "siguiente": 0})
        nuevos, siguiente = chatwoot.mensajes_operador(id_, desde=desde)
        return JSONResponse(
            {
                "ok": True,
                "mensajes": [{"id": m.id, "texto": m.contenido} for m in nuevos],
                "siguiente": siguiente,
            }
        )

    @router.websocket("/conversaciones/{id_}/ws")
    async def websocket_mensajes(websocket: WebSocket, id_: str, desde: int = 0) -> None:
        if not websocket_habilitado:
            log.warning("asistente ws rechazado sesion=%s motivo=deshabilitado", id_[:8])
            await websocket.close(code=1008)
            return
        await websocket.accept()
        log.info("asistente ws conectado sesion=%s desde=%d", id_[:8], max(0, desde))
        cola = notificador.suscribir(id_)
        try:
            cursor = await _enviar_nuevos(websocket, chatwoot, id_, max(0, desde))
            while True:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(cola.get(), timeout=INTERVALO_ENTREGA_WS_SEG)
                cursor = await _enviar_nuevos(websocket, chatwoot, id_, cursor)
        except WebSocketDisconnect:
            pass
        finally:
            notificador.desuscribir(id_, cola)
            log.info("asistente ws desconectado sesion=%s", id_[:8])

    registrar_webhook_chatwoot(router, chatwoot, secreto_webhook, notificador)


def registrar_webhook_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwoot | None,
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

    @router.post("/webhook/chatwoot/{token}")
    async def webhook_chatwoot(token: str, request: Request) -> JSONResponse:
        if not verificar_token_webhook(token, secreto_webhook):
            log.warning("asistente webhook token invalido")
            return JSONResponse({"ok": False}, status_code=401)
        cuerpo = await request.body()
        return _procesar_webhook_chatwoot(cuerpo, chatwoot, notificador)


def _extraer_mensaje_operador(cuerpo: bytes) -> tuple[str, str, str] | None:
    evento = json.loads(cuerpo.decode("utf-8"))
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


def _procesar_webhook_chatwoot(
    cuerpo: bytes, chatwoot: CanalChatwoot | None, notificador: NotificadorWs
) -> JSONResponse:
    if chatwoot is None:
        return JSONResponse({"ok": True, "registrado": False})
    try:
        datos = _extraer_mensaje_operador(cuerpo)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse({"ok": False}, status_code=400)
    if datos is None:
        log.info("asistente webhook bandeja sin mensaje de operador conversacion=-")
        return JSONResponse({"ok": True, "registrado": False})
    remota_id, contenido, mensaje_id = datos
    sesion_id = chatwoot.registrar_mensaje_operador(remota_id, contenido, mensaje_id=mensaje_id)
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
