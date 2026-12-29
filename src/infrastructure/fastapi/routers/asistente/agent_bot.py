# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/agent_bot.py
"""Endpoint del Agent Bot «MadyBot» en Chatwoot (T6b).

Chatwoot manda aquí los eventos message_created de la bandeja. Solo atendemos los mensajes del
visitante (message_type incoming, sender contact): los outgoing y los del propio bot se ignoran,
así no hay bucles. La respuesta del motor sale por la Application API con el token del bot.

Acá solo se lee el evento. Cuándo el bot responde, deriva, calla o reabre lo deciden los casos de
uso de `src/application/asistente/use_cases/agent_bot.py`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from functools import partial
from typing import Any, Final

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from src.adapters.asistente.controllers.decision_agent_bot import (
    TIPOS_DEL_EQUIPO,
    motivo_sin_datos,
    registrar_decision,
    tipo_sender,
)
from src.adapters.asistente.controllers.estados_bot import (
    EstadoCompartidoBotController,
    EstadosBotMemoriaController,
    TurnosBotMemoriaController,
)
from src.adapters.asistente.controllers.metricas import CONTADORES_AGENT_BOT, ContadoresController
from src.adapters.asistente.gateways.chatwoot_http import evento_legible, verificar_firma_agent_bot
from src.application.asistente.dtos.conversacion import DecisionBotResponse
from src.application.asistente.use_cases.agent_bot import (
    OCUPADO,
    ResponderVisitanteUseCase,
    SilenciarBotUseCase,
)
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import la_atiende_una_persona
from src.domain.asistente.ports import (
    AvisosWidgetGateway,
    CanalChatwootGateway,
    EstadosBotRepository,
    ResponderAgentBotGateway,
    TurnosBotRepository,
)
from src.domain.asistente.value_objects import PoliticaWhatsApp
from src.infrastructure.fastapi.dependencies import medicion_turno
from src.infrastructure.fastapi.dependencies.trabajos import (
    MAXIMO_RED,
    SinTurnoError,
    TrabajosEnHilos,
)
from starlette.background import BackgroundTask

log = logging.getLogger("asistente.agent_bot")

# Chatwoot corta el pedido a los 5 s y no lo reenvía; con 429 sí. Es el total que un mensaje puede
# esperar al anterior de su conversación, en este proceso y en los demás: deja 2 s para contestarlo.
ESPERA_TURNO_SEG: Final = 3.0
# Desde que llega el mensaje, hasta cuándo puede seguir la lectura previa a publicar: deja 1 s.
PLAZO_LECTURA_SEG: Final = 4.0


def _es_mensaje_del_visitante(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "incoming"
        and tipo_sender(evento) not in TIPOS_DEL_EQUIPO
    )


def procesar_evento(
    evento: dict[str, Any],
    conversar: Conversar,
    chatwoot: CanalChatwootGateway,
    responder: ResponderAgentBotGateway,
    textos: dict[str, str],
    notificador: AvisosWidgetGateway,
    politica: PoliticaWhatsApp | None = None,
    estados: EstadosBotRepository | None = None,
    *,
    contadores: ContadoresController | None = None,
    turnos: TurnosBotRepository | None = None,
    espera_seg: float = ESPERA_TURNO_SEG,
    queda: Callable[[], float] | None = None,
) -> DecisionBotResponse:
    """Atiende un evento. Devuelve si el bot respondió y por qué, y registra la decisión."""
    estados = estados if estados is not None else EstadosBotMemoriaController()
    silenciar = SilenciarBotUseCase(responder, estados)
    atender = ResponderVisitanteUseCase(
        conversar,
        chatwoot,
        responder,
        notificador,
        estados,
        turnos if turnos is not None else TurnosBotMemoriaController(),
        textos=textos,
        politica=politica,
    )
    decision = _decidir(evento, silenciar, atender, espera_seg, queda)
    registrar_decision(evento, decision, contadores)
    return decision


def _decidir(
    evento: dict[str, Any],
    silenciar: SilenciarBotUseCase,
    atender: ResponderVisitanteUseCase,
    espera_seg: float,
    queda: Callable[[], float] | None,
) -> DecisionBotResponse:
    """Según quién escribió: una persona del equipo, el visitante o alguien que se ignora."""
    if _es_saliente_humano(evento):
        return silenciar.execute(_conversacion(evento))
    datos = _mensaje_del_visitante(evento)
    if datos is None:
        return DecisionBotResponse(False, motivo_sin_datos(evento))
    asignada = _asignada_a_una_persona(evento)
    return atender.execute(*datos, espera_seg, asignada=asignada, queda=queda)


def _asignada_a_una_persona(evento: dict[str, Any]) -> bool:
    """Lo que el evento dice de la conversación; puede haber cambiado después."""
    conversacion = evento.get("conversation") or {}
    meta = conversacion.get("meta")
    tipo = meta.get("assignee_type") if isinstance(meta, dict) else None
    return la_atiende_una_persona(conversacion.get("status"), tipo)


def _conversacion(evento: dict[str, Any]) -> str:
    return str((evento.get("conversation") or {}).get("id", ""))


def _mensaje_del_visitante(evento: dict[str, Any]) -> tuple[str, str, str] | None:
    """(conversación, texto, id) de un mensaje del visitante, o None si no lo es o está vacío."""
    if not _es_mensaje_del_visitante(evento):
        return None
    remota_id = _conversacion(evento)
    contenido = str(evento.get("content") or "").strip()
    mensaje_id = str(evento.get("id") or "")
    return (remota_id, contenido, mensaje_id) if remota_id and contenido else None


def _es_saliente_humano(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "outgoing"
        and (evento.get("sender") or {}).get("type") == "user"
    )


async def _en_su_turno(
    hilos: TrabajosEnHilos,
    evento: dict[str, Any],
    trabajo: Callable[..., DecisionBotResponse],
) -> tuple[DecisionBotResponse, bool]:
    """Corre `trabajo` cuando termina el mensaje anterior; si la espera vence, pide el reenvío.
    Solo hacen fila los mensajes del visitante. Devuelve también si `trabajo` corrió: si no, falta
    registrar la decisión."""
    if _es_saliente_humano(evento):
        # Que escribió una persona no hace fila ni vence: calla al bot aunque esté contestando.
        return await hilos.ejecutar(trabajo), True
    if _mensaje_del_visitante(evento) is None:
        return DecisionBotResponse(False, motivo_sin_datos(evento)), False
    llegada, desde = time.monotonic(), time.perf_counter()
    limite, vence = llegada + ESPERA_TURNO_SEG, llegada + PLAZO_LECTURA_SEG

    def queda() -> float:
        return vence - time.monotonic()

    def con_lo_que_queda() -> DecisionBotResponse:
        medicion_turno.sumar("espera", desde)
        return trabajo(espera_seg=max(0.0, limite - time.monotonic()), queda=queda)

    try:
        return await hilos.ejecutar(con_lo_que_queda, _conversacion(evento), ESPERA_TURNO_SEG), True
    except SinTurnoError:
        medicion_turno.sumar("espera", desde)
        return DecisionBotResponse(False, OCUPADO, reintentar=True), False


async def _en_su_turno_medido(
    hilos: TrabajosEnHilos,
    evento: dict[str, Any],
    trabajo: Callable[..., DecisionBotResponse],
) -> tuple[DecisionBotResponse, bool]:
    """Deja en el registro cuánto tardó el turno. Los eventos que el bot ignora no se miden."""
    if _mensaje_del_visitante(evento) is None:
        return await _en_su_turno(hilos, evento, trabajo)
    anterior, motivo, bien = medicion_turno.empezar(), "excepcion", False
    try:
        decision, registrada = await _en_su_turno(hilos, evento, trabajo)
        motivo = decision.motivo
        bien = not decision.reintentar and motivo != "error_chatwoot"
        return decision, registrada
    finally:
        medicion_turno.terminar(anterior, motivo, bien)


def registrar_ruta_agent_bot(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwootGateway,
    responder: ResponderAgentBotGateway,
    textos: dict[str, str],
    notificador: AvisosWidgetGateway,
    politica: PoliticaWhatsApp | None = None,
    *,
    ahora: Callable[[], float] = time.time,
    contadores: ContadoresController | None = CONTADORES_AGENT_BOT,
    estados: EstadosBotRepository | None = None,
    turnos: TurnosBotRepository | None = None,
) -> None:
    """Cerrado por defecto: sin CHATWOOT_AGENT_BOT_SECRET la ruta no se monta."""
    if not secreto:
        log.error("agent bot sin CHATWOOT_AGENT_BOT_SECRET: /api/asistente/agent-bot no se monta")
        return
    estados_bot = estados if estados is not None else EstadosBotMemoriaController()
    turnos_bot = turnos if turnos is not None else TurnosBotMemoriaController()
    hilos = TrabajosEnHilos(MAXIMO_RED)

    @router.post("/agent-bot")
    async def agent_bot(request: Request) -> JSONResponse:
        cuerpo = await request.body()
        firma_ok = verificar_firma_agent_bot(
            cuerpo,
            request.headers.get("x-chatwoot-timestamp", ""),
            request.headers.get("x-chatwoot-signature", ""),
            secreto,
            int(ahora()),
        )
        if not firma_ok:
            log.warning("agent bot: firma invalida o fuera de ventana")
            return JSONResponse({"ok": False}, status_code=401)
        try:
            evento = json.loads(cuerpo.decode("utf-8"))
        except (ValueError, RecursionError):
            return JSONResponse({"ok": False}, status_code=400)
        if not evento_legible(evento):
            log.warning("agent bot: evento con formato inesperado, se ignora")
            return JSONResponse({"ok": True, "respondio": False})
        argumentos = (conversar, chatwoot, responder, textos, notificador, politica, estados_bot)
        trabajo = partial(
            procesar_evento, evento, *argumentos, contadores=contadores, turnos=turnos_bot
        )
        decision, registrada = await _en_su_turno_medido(hilos, evento, trabajo)
        registrar = partial(registrar_decision, evento, decision, contadores)
        # Escribe en la base, que puede estar tomada: en un hilo y con la respuesta ya enviada.
        despues = None if registrada else BackgroundTask(hilos.ejecutar, registrar)
        # Con 429 Chatwoot reenvía el evento a los 3 s: para entonces ya se sabe si se atendió.
        estado_http = 429 if decision.reintentar else 200
        return JSONResponse(
            {"ok": True, "respondio": decision.respondio}, estado_http, background=despues
        )


def registrar_agent_bot_si_hay(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwootGateway | None,
    responder: ResponderAgentBotGateway | None,
    textos: dict[str, str],
    notificador: AvisosWidgetGateway,
    politica: PoliticaWhatsApp | None,
    compartido: EstadoCompartidoBotController,
) -> None:
    """Sin bandeja o sin agente configurado, no hay endpoint del bot."""
    if chatwoot is None or responder is None:
        return
    registrar_ruta_agent_bot(
        router,
        secreto,
        conversar,
        chatwoot,
        responder,
        textos,
        notificador,
        politica,
        contadores=compartido.contadores,
        estados=compartido.estados,
        turnos=compartido.turnos,
    )
