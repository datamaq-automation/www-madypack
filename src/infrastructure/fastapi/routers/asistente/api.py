# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/api.py
"""API del asistente (SPEC 20, §4): crear una conversación y mandarle mensajes. Solo JSON.

    POST /api/asistente/conversaciones                → {ok, id, estado, respuesta}
    POST /api/asistente/conversaciones/{id}/mensajes  → {ok, id, estado, respuesta}

`respuesta` es {clave, opciones, dato, texto}: claves fijas, nunca el texto del cliente. `texto`
es el aprobado para esa clave (texts.yaml), con «{dato}» reemplazado; vacío si no hay. Las
protecciones (Turnstile, límite por IP) entran como `admitir`, que arma la composición: este
módulo no conoce el resto del sitio.
"""

from __future__ import annotations

import io
import logging
import struct
import time
import unicodedata
import wave
from collections.abc import Callable, Mapping
from functools import partial
from typing import Annotated

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from src.adapters.asistente.controllers.estados_bot import (
    EstadoCompartidoBotController,
    EstadosBotMemoriaController,
    TurnosBotMemoriaController,
)
from src.adapters.asistente.controllers.metricas import CONTADORES_AGENT_BOT
from src.application.asistente.dtos.audio import ClasificarAudioRequest
from src.application.asistente.use_cases.clasificar_audio import ClasificarAudioUseCase
from src.application.asistente.use_cases.conversar import Conversar, Turno
from src.application.asistente.use_cases.previsualizar_logo import PrevisualizarLogoUseCase
from src.application.asistente.use_cases.registrar_lead import RegistrarLeadAsistenteUseCase
from src.domain.asistente.entities import texto_de_respuesta
from src.domain.asistente.ports import CanalChatwootGateway, ResponderAgentBotGateway
from src.domain.asistente.value_objects import (
    ConfigFlexografia,
    PoliticaWhatsApp,
    Respuesta,
    SenalAudio,
)
from src.infrastructure.fastapi.dependencies.trabajos import MAXIMO_CALCULO, TrabajosEnHilos
from src.infrastructure.fastapi.routers.asistente.agent_bot import (
    registrar_agent_bot_si_hay,
)
from src.infrastructure.fastapi.routers.asistente.chatwoot_rutas import (
    NotificadorWs,
    registrar_rutas_chatwoot,
)
from src.infrastructure.fastapi.routers.asistente.contacto import registrar_ruta_contacto
from src.infrastructure.fastapi.routers.asistente.errores_widget import registrar_ruta_errores
from src.infrastructure.fastapi.routers.asistente.metricas import registrar_metricas
from src.infrastructure.fastapi.routers.asistente.modo_chatwoot import (
    mensaje_chatwoot,
    respuesta_sin_bot,
    sin_entrega,
)
from src.infrastructure.fastapi.routers.asistente.vista_previa_logo import (
    registrar_rutas_vista_previa_logo,
)

LARGO_MAXIMO_MENSAJE = 500
# admitir(request, token) -> None si pasa, o el código HTTP del rechazo (422, 429).
Admitir = Callable[[Request, str], int | None]
log = logging.getLogger("asistente.api")


def _log_turno(
    evento: str,
    turno: Turno,
    textos: Mapping[str, str],
    *,
    latencia_ms: float | None = None,
) -> None:
    clave = turno.respuesta.clave
    texto_vacio = not textos.get(clave, "")
    if latencia_ms is None:
        log.info(
            "asistente %s sesion=%s estado=%s clave=%s texto_vacio=%s opciones=%d",
            evento,
            turno.id[:8],
            turno.estado,
            clave,
            texto_vacio,
            len(turno.respuesta.opciones),
        )
    else:
        log.info(
            "asistente %s sesion=%s estado=%s clave=%s texto_vacio=%s opciones=%d latencia_ms=%.1f",
            evento,
            turno.id[:8],
            turno.estado,
            clave,
            texto_vacio,
            len(turno.respuesta.opciones),
            latencia_ms,
        )
    if texto_vacio:
        log.warning("asistente texto vacío para clave=%s (texts.yaml sin aprobar)", clave)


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
    chatwoot: CanalChatwootGateway | None = None,
    secreto_webhook: str = "",
    audio_habilitado: bool = False,
    modelo_audio: object | None = None,
    umbral_audio: float = 0.65,
    registrar_lead: RegistrarLeadAsistenteUseCase | None = None,
    extraer_ip: Callable[[Request], str] | None = None,
    agente_bot: ResponderAgentBotGateway | None = None,
    secreto_agent_bot: str = "",
    politica: PoliticaWhatsApp | None = None,
    metricas_token: str = "",
    compartido: EstadoCompartidoBotController | None = None,
    caso_logo: PrevisualizarLogoUseCase | None = None,
    config_flexo: ConfigFlexografia | None = None,
) -> APIRouter:
    textos = dict(textos or {})
    router = APIRouter(prefix="/api/asistente")
    notificador = NotificadorWs()
    registrar_ruta_errores(router)

    _registrar_conversacion(router, conversar, admitir, chatwoot, textos)
    registrar_rutas_chatwoot(router, chatwoot, secreto_webhook, notificador, conversar)
    _registrar_bot_y_metricas(
        router,
        secreto_agent_bot,
        conversar,
        chatwoot,
        agente_bot,
        textos,
        notificador,
        politica,
        metricas_token,
        compartido,
    )
    if registrar_lead is not None:
        obtener_ip = extraer_ip or (lambda req: req.client.host if req.client else "")
        registrar_ruta_contacto(router, registrar_lead, obtener_ip, _json, textos, chatwoot)
    if audio_habilitado:
        _registrar_ruta_audio(router, conversar, textos, chatwoot, modelo_audio, umbral_audio)
    if caso_logo is not None and config_flexo is not None:
        registrar_rutas_vista_previa_logo(router, caso_logo, config_flexo)
    return router


def _registrar_conversacion(
    router: APIRouter,
    conversar: Conversar,
    admitir: Admitir,
    chatwoot: CanalChatwootGateway | None,
    textos: dict[str, str],
) -> None:
    """Inicio de conversación y mensajes del visitante (modo local o Chatwoot)."""

    @router.post("/conversaciones")
    def nueva(
        request: Request,
        datos: Annotated[NuevaConversacion, Body()] = NuevaConversacion(),  # noqa: B008
    ) -> JSONResponse:
        rechazo = admitir(request, datos.token)
        if rechazo is not None:
            log.warning("asistente inicio rechazado codigo=%s", rechazo)
            return JSONResponse({"ok": False}, status_code=rechazo)
        t0 = time.perf_counter()
        turno = conversar.iniciar()
        latencia_ms = (time.perf_counter() - t0) * 1000
        if chatwoot is not None:
            # La conversación de Chatwoot se crea recién con el primer mensaje.
            return respuesta_sin_bot(turno.id, textos.get(turno.respuesta.clave, ""))
        _log_turno("inicio", turno, textos, latencia_ms=latencia_ms)
        return _json(turno, textos)

    @router.post("/conversaciones/{id_}/mensajes")
    def mensaje(id_: str, datos: Mensaje) -> JSONResponse:
        if chatwoot is not None:
            return mensaje_chatwoot(conversar, chatwoot, id_, datos.texto)
        t0 = time.perf_counter()
        turno = conversar.mensaje(id_, datos.texto)
        latencia_ms = (time.perf_counter() - t0) * 1000
        if turno is None:
            log.warning("asistente sesion no encontrada sesion=%s", id_[:8])
            return JSONResponse({"ok": False}, status_code=404)
        _log_turno("turno", turno, textos, latencia_ms=latencia_ms)
        return _json(turno, textos)


def _registrar_bot_y_metricas(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwootGateway | None,
    agente: ResponderAgentBotGateway | None,
    textos: dict[str, str],
    notificador: NotificadorWs,
    politica: PoliticaWhatsApp | None,
    metricas_token: str,
    compartido: EstadoCompartidoBotController | None,
) -> None:
    """Agent Bot y métricas sobre el estado compartido (en memoria si no se pasa)."""
    bot = compartido or EstadoCompartidoBotController(
        EstadosBotMemoriaController(), CONTADORES_AGENT_BOT, TurnosBotMemoriaController()
    )
    registrar_metricas(router, metricas_token, bot.contadores)
    registrar_agent_bot_si_hay(
        router, secreto, conversar, chatwoot, agente, textos, notificador, politica, bot
    )


def _json(turno: Turno, textos: Mapping[str, str]) -> JSONResponse:
    r = turno.respuesta
    texto = texto_de_respuesta(r, textos)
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
    modelo_audio: object | None,
) -> tuple[str, float] | None:
    if modelo_audio is None:
        return None
    try:
        senal = _decodificar_wav_bytes(crudo)
    except (ValueError, wave.Error, EOFError):
        return None
    caso = ClasificarAudioUseCase(modelo_audio)  # type: ignore[arg-type]
    res = caso.execute(ClasificarAudioRequest(senal=senal))
    return (res.etiqueta, res.confianza) if res is not None else None


def _procesar_audio(
    id_: str,
    crudo: bytes,
    conversar: Conversar,
    textos: Mapping[str, str],
    chatwoot: CanalChatwootGateway | None,
    modelo_audio: object | None,
    umbral_audio: float,
) -> JSONResponse:
    estado = conversar.estado_actual(id_)
    if estado is None:
        return JSONResponse({"ok": False}, status_code=404)
    if chatwoot is not None:
        entregado = chatwoot.enviar_audio(id_, crudo)
        return respuesta_sin_bot(id_) if entregado else sin_entrega(id_)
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
    chatwoot: CanalChatwootGateway | None,
    modelo_audio: object | None,
    umbral_audio: float,
) -> None:
    hilos = TrabajosEnHilos(MAXIMO_CALCULO)

    @router.post("/conversaciones/{id_}/audio")
    async def audio(id_: str, request: Request) -> JSONResponse:
        crudo = await request.body()
        argumentos = (id_, crudo, conversar, textos, chatwoot, modelo_audio, umbral_audio)
        return await hilos.ejecutar(partial(_procesar_audio, *argumentos), id_)
