# SPDX-License-Identifier: AGPL-3.0-or-later
"""API del asistente (SPEC 20, §4): crear una conversación y mandarle mensajes. Solo JSON.

    POST /api/asistente/conversaciones                → {ok, id, estado, respuesta}
    POST /api/asistente/conversaciones/{id}/mensajes  → {ok, id, estado, respuesta}

`respuesta` es {clave, opciones, dato, texto}: claves fijas, nunca el texto del cliente. `texto`
es el aprobado para esa clave (textos.yaml), con «{dato}» reemplazado; vacío si no hay. Las
protecciones (Turnstile, límite por IP) entran como `admitir`, que arma la composición: este
módulo no conoce el resto del sitio.
"""

from __future__ import annotations

import asyncio
import json
import logging
import unicodedata
from collections.abc import Callable, Mapping
from typing import Annotated

from fastapi import APIRouter, Body, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from adapters.asistente.gateways.chatwoot_http import verificar_firma_webhook
from application.asistente.gateways.chatwoot import CanalChatwoot
from application.asistente.use_cases.conversar import Conversar, Turno

LARGO_MAXIMO_MENSAJE = 500
# admitir(request, token) -> None si pasa, o el código HTTP del rechazo (422, 429).
Admitir = Callable[[Request, str], int | None]
log = logging.getLogger("asistente.api")


def _log_turno(evento: str, turno: Turno, textos: Mapping[str, str]) -> None:
    clave = turno.respuesta.clave
    texto_vacio = not textos.get(clave, "")
    log.info(
        "asistente %s sesion=%s estado=%s clave=%s texto_vacio=%s opciones=%d",
        evento,
        turno.id[:8],
        turno.estado,
        clave,
        texto_vacio,
        len(turno.respuesta.opciones),
    )
    if texto_vacio:
        log.warning("asistente texto vacío para clave=%s (textos.yaml sin aprobar)", clave)


class NuevaConversacion(BaseModel):
    token: str = Field(default="", max_length=4096)


# R12: caracteres de control (salvo tab y saltos de línea) y de formato (Cf: override bidi,
# espacios de ancho cero) no llegan a la conversación: el mensaje se rechaza con 422.
_SALTOS_PERMITIDOS = frozenset("\t\n\r")


class Mensaje(BaseModel):
    texto: str = Field(min_length=1, max_length=LARGO_MAXIMO_MENSAJE)

    @field_validator("texto")
    @classmethod
    def _texto_utilizable(cls, texto: str) -> str:
        if not texto.strip():
            raise ValueError("el mensaje no puede ser solo espacios")
        for caracter in texto:
            if caracter in _SALTOS_PERMITIDOS:
                continue
            if unicodedata.category(caracter) in ("Cc", "Cf"):
                raise ValueError("el mensaje tiene caracteres de control")
        return texto


def crear_router_asistente(
    conversar: Conversar,
    admitir: Admitir,
    textos: Mapping[str, str] | None = None,
    *,
    chatwoot: CanalChatwoot | None = None,
    secreto_webhook: str = "",
    websocket_habilitado: bool = False,
) -> APIRouter:
    textos = dict(textos or {})
    router = APIRouter(prefix="/api/asistente")
    notificador = _NotificadorWs()

    @router.post("/conversaciones")
    def nueva(
        request: Request,
        datos: Annotated[NuevaConversacion, Body()] = NuevaConversacion(),  # noqa: B008
    ) -> JSONResponse:
        rechazo = admitir(request, datos.token)
        if rechazo is not None:
            log.warning("asistente inicio rechazado codigo=%s", rechazo)
            return JSONResponse({"ok": False}, status_code=rechazo)
        turno = conversar.iniciar()
        _log_turno("inicio", turno, textos)
        if chatwoot is not None:
            chatwoot.iniciar_conversacion(turno.id)
        return _json(turno, textos)

    @router.post("/conversaciones/{id_}/mensajes")
    def mensaje(id_: str, datos: Mensaje) -> JSONResponse:
        turno = conversar.mensaje(id_, datos.texto)
        if turno is None:
            log.warning("asistente sesion no encontrada sesion=%s", id_[:8])
            return JSONResponse({"ok": False}, status_code=404)
        _log_turno("turno", turno, textos)
        _espejar_en_chatwoot(chatwoot, textos, id_, datos.texto, turno)
        return _json(turno, textos)

    _registrar_rutas_chatwoot(router, chatwoot, secreto_webhook, notificador, websocket_habilitado)
    return router


class _NotificadorWs:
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


def _espejar_en_chatwoot(
    chatwoot: CanalChatwoot | None,
    textos: Mapping[str, str],
    id_: str,
    texto_cliente: str,
    turno: Turno,
) -> None:
    if chatwoot is None:
        return
    chatwoot.enviar_mensaje(id_, texto_cliente, tipo="incoming")
    respuesta_texto = textos.get(turno.respuesta.clave, "").replace(
        "{dato}", turno.respuesta.dato or ""
    )
    if respuesta_texto:
        chatwoot.enviar_mensaje(id_, respuesta_texto, tipo="outgoing")


def _registrar_rutas_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwoot | None,
    secreto_webhook: str,
    notificador: _NotificadorWs,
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
            if chatwoot is not None:
                nuevos, _ = chatwoot.mensajes_operador(id_, desde=max(0, desde))
                for m in nuevos:
                    await websocket.send_json({"id": m.id, "texto": m.contenido})
            while True:
                payload = await cola.get()
                await websocket.send_json(payload)
        except WebSocketDisconnect:
            pass
        finally:
            notificador.desuscribir(id_, cola)
            log.info("asistente ws desconectado sesion=%s", id_[:8])

    @router.post("/webhook/chatwoot")
    async def webhook_chatwoot(request: Request) -> JSONResponse:
        cuerpo = await request.body()
        firma = request.headers.get("x-chatwoot-signature", "")
        if secreto_webhook and not verificar_firma_webhook(cuerpo, firma, secreto_webhook):
            log.warning("asistente webhook firma invalida")
            return JSONResponse({"ok": False}, status_code=401)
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
    cuerpo: bytes, chatwoot: CanalChatwoot | None, notificador: _NotificadorWs
) -> JSONResponse:
    if chatwoot is None:
        return JSONResponse({"ok": True, "registrado": False})
    try:
        datos = _extraer_mensaje_operador(cuerpo)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse({"ok": False}, status_code=400)
    if datos is None:
        return JSONResponse({"ok": True, "registrado": False})
    remota_id, contenido, mensaje_id = datos
    sesion_id = chatwoot.registrar_mensaje_operador(remota_id, contenido, mensaje_id=mensaje_id)
    if sesion_id is not None:
        notificador.notificar(sesion_id, {"id": mensaje_id, "texto": contenido})
    return JSONResponse({"ok": True, "registrado": sesion_id is not None})


def _json(turno: Turno, textos: Mapping[str, str]) -> JSONResponse:
    r = turno.respuesta
    texto = textos.get(r.clave, "").replace("{dato}", r.dato or "")
    return JSONResponse(
        {
            "ok": True,
            "id": turno.id,
            "estado": turno.estado,
            "respuesta": {
                "clave": r.clave,
                "opciones": list(r.opciones),
                "dato": r.dato,
                "texto": texto,
            },
        }
    )
