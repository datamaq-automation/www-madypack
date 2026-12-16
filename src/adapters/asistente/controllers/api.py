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
import io
import json
import logging
import struct
import unicodedata
import wave
from collections.abc import Callable, Mapping
from typing import Annotated

from fastapi import APIRouter, Body, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from adapters.asistente.controllers.agent_bot import PoliticaWhatsApp, registrar_agent_bot_si_hay
from adapters.asistente.controllers.contacto import registrar_ruta_contacto
from adapters.asistente.controllers.errores_widget import registrar_ruta_errores
from adapters.asistente.controllers.metricas import registrar_metricas
from adapters.asistente.controllers.modo_chatwoot import (
    inicio_chatwoot,
    mensaje_chatwoot,
    respuesta_sin_bot,
)
from adapters.asistente.gateways.chatwoot_http import verificar_token_webhook
from application.asistente.gateways.chatwoot import CanalChatwoot, ResponderAgentBot
from application.asistente.gateways.espectro import extraer_mfcc
from application.asistente.gateways.habla import SenalAudio
from application.asistente.gateways.hmm import ClasificadorHMM
from application.asistente.use_cases.conversar import Conversar, Turno
from application.asistente.use_cases.registrar_lead import RegistrarLeadAsistente
from domain.asistente.value_objects import Respuesta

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
    audio_habilitado: bool = False,
    modelo_audio: ClasificadorHMM | None = None,
    umbral_audio: float = 0.65,
    registrar_lead: RegistrarLeadAsistente | None = None,
    extraer_ip: Callable[[Request], str] | None = None,
    agente_bot: ResponderAgentBot | None = None,
    secreto_agent_bot: str = "",
    politica: PoliticaWhatsApp | None = None,
    metricas_token: str = "",
) -> APIRouter:
    textos = dict(textos or {})
    router = APIRouter(prefix="/api/asistente")
    notificador = _NotificadorWs()
    registrar_metricas(router, metricas_token)
    registrar_ruta_errores(router)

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
        if chatwoot is not None:
            return inicio_chatwoot(chatwoot, turno.id)
        _log_turno("inicio", turno, textos)
        return _json(turno, textos)

    @router.post("/conversaciones/{id_}/mensajes")
    def mensaje(id_: str, datos: Mensaje) -> JSONResponse:
        if chatwoot is not None:
            return mensaje_chatwoot(conversar, chatwoot, id_, datos.texto)
        turno = conversar.mensaje(id_, datos.texto)
        if turno is None:
            log.warning("asistente sesion no encontrada sesion=%s", id_[:8])
            return JSONResponse({"ok": False}, status_code=404)
        _log_turno("turno", turno, textos)
        return _json(turno, textos)

    _registrar_rutas_chatwoot(router, chatwoot, secreto_webhook, notificador, websocket_habilitado)
    registrar_agent_bot_si_hay(
        router, secreto_agent_bot, conversar, chatwoot, agente_bot, textos, notificador, politica
    )
    if registrar_lead is not None:
        obtener_ip = extraer_ip or (lambda req: req.client.host if req.client else "")
        registrar_ruta_contacto(router, registrar_lead, obtener_ip, _json, textos, chatwoot)
    if audio_habilitado:
        _registrar_ruta_audio(router, conversar, textos, chatwoot, modelo_audio, umbral_audio)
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

    _registrar_webhook_chatwoot(router, chatwoot, secreto_webhook, notificador)


def _registrar_webhook_chatwoot(
    router: APIRouter,
    chatwoot: CanalChatwoot | None,
    secreto_webhook: str,
    notificador: _NotificadorWs,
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
    cuerpo: bytes, chatwoot: CanalChatwoot | None, notificador: _NotificadorWs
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


_MAX_BYTES_WAV = 1_048_576


def _decodificar_wav_bytes(crudo: bytes) -> SenalAudio:
    if not crudo or len(crudo) > _MAX_BYTES_WAV:
        raise ValueError("tamaño de audio WAV inválido")
    with wave.open(io.BytesIO(crudo), "rb") as archivo:
        canales = archivo.getnchannels()
        ancho = archivo.getsampwidth()
        frecuencia = archivo.getframerate()
        cuadros = archivo.getnframes()
        if ancho != 2 or canales < 1 or cuadros < 1:
            raise ValueError("formato WAV no soportado")
        datos = archivo.readframes(cuadros)
    total = len(datos) // 2
    enteros = struct.unpack(f"<{total}h", datos)
    if canales == 1:
        muestras = tuple(v / 32768.0 for v in enteros)
    else:
        muestras = tuple(
            sum(enteros[i : i + canales]) / (canales * 32768.0) for i in range(0, total, canales)
        )
    return SenalAudio(muestras=muestras, frecuencia_muestreo=frecuencia)


def _clasificar_audio_wav(
    crudo: bytes,
    modelo_audio: ClasificadorHMM | None,
) -> tuple[str, float] | None:
    if modelo_audio is None:
        return None
    try:
        senal = _decodificar_wav_bytes(crudo)
    except (ValueError, wave.Error, EOFError):
        return None
    mfcc = extraer_mfcc(senal, tamano_trama=256, salto=128)
    if not mfcc:
        return None
    pred = modelo_audio.predecir_con_confianza(mfcc)
    return pred.etiqueta, pred.confianza


def _procesar_audio(
    id_: str,
    crudo: bytes,
    conversar: Conversar,
    textos: Mapping[str, str],
    chatwoot: CanalChatwoot | None,
    modelo_audio: ClasificadorHMM | None,
    umbral_audio: float,
) -> JSONResponse:
    estado = conversar.estado_actual(id_)
    if estado is None:
        return JSONResponse({"ok": False}, status_code=404)
    if chatwoot is not None:
        chatwoot.enviar_audio(id_, crudo)
        return respuesta_sin_bot(id_)
    clasificado = _clasificar_audio_wav(crudo, modelo_audio)
    if clasificado is None:
        return JSONResponse({"ok": False}, status_code=422)
    etiqueta, confianza = clasificado
    if confianza < umbral_audio:
        if estado == "derivada" and chatwoot is not None:
            chatwoot.enviar_audio(id_, crudo)
        return _json(
            Turno(id_, Respuesta("confirmar_audio", ("si", "no"), etiqueta), estado), textos
        )
    turno = conversar.mensaje(id_, etiqueta)
    if turno is None:
        return JSONResponse({"ok": False}, status_code=404)
    _log_turno("audio", turno, textos)
    return _json(turno, textos)


def _registrar_ruta_audio(
    router: APIRouter,
    conversar: Conversar,
    textos: Mapping[str, str],
    chatwoot: CanalChatwoot | None,
    modelo_audio: ClasificadorHMM | None,
    umbral_audio: float,
) -> None:
    @router.post("/conversaciones/{id_}/audio")
    async def audio(id_: str, request: Request) -> JSONResponse:
        crudo = await request.body()
        return _procesar_audio(id_, crudo, conversar, textos, chatwoot, modelo_audio, umbral_audio)
