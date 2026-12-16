# SPDX-License-Identifier: AGPL-3.0-or-later
"""Endpoint del Agent Bot «MadyBot» en Chatwoot (T6b).

Chatwoot manda aquí los eventos message_created de la bandeja. Solo atendemos los mensajes del
visitante (message_type incoming, sender contact): los outgoing y los del propio bot se ignoran,
así no hay bucles. La respuesta del motor sale por la Application API con el token del bot.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from adapters.asistente.gateways.chatwoot_http import verificar_firma_agent_bot
from application.asistente.gateways.chatwoot import CanalChatwoot, ResponderAgentBot
from application.asistente.use_cases.conversar import Conversar, Turno

log = logging.getLogger("asistente.agent_bot")


class _NotificadorLike(Protocol):
    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None: ...


def _texto_del_turno(turno: Turno, textos: dict[str, str]) -> str:
    r = turno.respuesta
    return textos.get(r.clave, "").replace("{dato}", r.dato or "")


# Clave del motor → motivo de la lista configurable (ASISTENTE_MOTIVOS_WHATSAPP).
ETIQUETA_WHATSAPP = "derivado_whatsapp"
ETIQUETA_HUMANO = "atiende_agente"
TEXTO_CONTACTO = "estado_contacto"
MOTIVO_POR_CLAVE = {
    "derivar_pedido_del_cliente": "pedido_cliente",
    "derivar_fuera_de_catalogo": "fuera_de_catalogo",
    "derivar_sin_precio": "sin_precio",
    "derivar_no_entiende": "no_entiende",
    "precio": "precio_con_datos",
}


@dataclass(frozen=True)
class PoliticaWhatsApp:
    """Qué motivos dan el enlace de WhatsApp de ventas, y cómo se arma el enlace (ref → URL)."""

    motivos: frozenset[str]
    enlace: Callable[[str, str], str]


# Chatwoot 4.20.1 manda el sender de Message#webhook_data: el usuario trae type «user», el bot
# «agent_bot» y el contacto NO trae type (ese campo solo está en push_event_data).
TIPOS_DEL_EQUIPO = frozenset({"user", "agent_bot"})


def _tipo_sender(evento: dict[str, Any]) -> str:
    return str((evento.get("sender") or {}).get("type") or "")


def _es_mensaje_del_visitante(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "incoming"
        and _tipo_sender(evento) not in TIPOS_DEL_EQUIPO
    )


@dataclass(frozen=True)
class Decision:
    """Qué hizo el bot con un evento y por qué. Lo lee `_registrar` (log) y los contadores."""

    respondio: bool
    motivo: str


def _motivo_sin_datos(evento: dict[str, Any]) -> str:
    if evento.get("event") != "message_created":
        return "ignorado_evento"
    if evento.get("message_type") != "incoming":
        return "ignorado_outgoing"
    if _tipo_sender(evento) in TIPOS_DEL_EQUIPO:
        return "ignorado_remitente_equipo"
    return "sin_texto"


def _registrar(evento: dict[str, Any], decision: Decision) -> None:
    """Una línea de info por decisión. Sin contenido de mensajes ni datos personales: solo
    metadatos del evento y el id de la conversación de Chatwoot (correlación)."""
    log.info(
        "agent bot: decision respondio=%s motivo=%s evento=%s message_type=%s sender_type=%s "
        "status=%s conversacion=%s",
        decision.respondio,
        decision.motivo,
        evento.get("event") or "-",
        evento.get("message_type") or "-",
        _tipo_sender(evento) or "-",
        (evento.get("conversation") or {}).get("status") or "-",
        (evento.get("conversation") or {}).get("id") or "-",
    )


def _atendible(estado: str | None) -> bool:
    # Derivada: el bot ya no responde en esta conversación; la atiende la bandeja.
    return estado is not None and estado != "derivada"


@dataclass
class EstadoBot:
    """Estado del bot en una conversación de Chatwoot, con política de WhatsApp."""

    motor: str
    wa_enviado: bool = False
    motivo_wa: str = "desconocido"
    # El motor llegó a derivada o cierre: el próximo mensaje arranca una conversación nueva.
    cerrada: bool = False
    # Un agente humano escribió en la conversación: el bot calla en ella.
    silenciada: bool = False


def procesar_evento(
    evento: dict[str, Any],
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    politica: PoliticaWhatsApp | None = None,
    estados: dict[str, EstadoBot] | None = None,
) -> bool:
    """Atiende un evento. Devuelve True si el bot respondió y registra el motivo de la decisión.

    Sin `politica`: comportamiento anterior (derivada = silencio, sin enlace de WhatsApp).
    Con `politica`: al derivar por un motivo de la lista manda el enlace de ventas y la etiqueta,
    y sigue atendiendo en una conversación nueva del motor.
    """
    decision = _decidir(
        evento, conversar, chatwoot, responder, textos, notificador, politica, estados
    )
    _registrar(evento, decision)
    return decision.respondio


def _decidir(
    evento: dict[str, Any],
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    politica: PoliticaWhatsApp | None,
    estados: dict[str, EstadoBot] | None,
) -> Decision:
    if _es_saliente_humano(evento):
        _silenciar(evento, responder, estados if estados is not None else {})
        return Decision(False, "agente_humano")
    datos = _mensaje_del_visitante(evento)
    if datos is None:
        return Decision(False, _motivo_sin_datos(evento))
    remota_id, contenido = datos
    if politica is None:
        sesion = chatwoot.remota_a_sesion.get(remota_id)
        if sesion is None:
            return Decision(False, "sin_sesion")
        return _atender_sin_politica(
            remota_id, sesion, contenido, conversar, chatwoot, responder, textos, notificador
        )
    return _atender_con_politica(
        remota_id,
        contenido,
        estados if estados is not None else {},
        conversar,
        chatwoot,
        responder,
        textos,
        notificador,
        politica,
    )


def _mensaje_del_visitante(evento: dict[str, Any]) -> tuple[str, str] | None:
    """(conversación, texto) de un mensaje del visitante, o None si no lo es o está vacío."""
    if not _es_mensaje_del_visitante(evento):
        return None
    remota_id = str((evento.get("conversation") or {}).get("id", ""))
    contenido = str(evento.get("content") or "").strip()
    return (remota_id, contenido) if remota_id and contenido else None


def _es_saliente_humano(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "outgoing"
        and (evento.get("sender") or {}).get("type") == "user"
    )


def _silenciar(
    evento: dict[str, Any], responder: ResponderAgentBot, estados: dict[str, EstadoBot]
) -> None:
    remota_id = str((evento.get("conversation") or {}).get("id", ""))
    if not remota_id:
        return
    estado = estados.setdefault(remota_id, EstadoBot(motor=""))
    if not estado.silenciada:
        estado.silenciada = True
        responder.etiquetar(remota_id, ETIQUETA_HUMANO)


def _atender_sin_politica(
    remota_id: str,
    sesion: str,
    contenido: str,
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
) -> Decision:
    estado = conversar.estado_actual(sesion)
    if not _atendible(estado):
        return Decision(False, "sin_estado" if estado is None else "derivada")
    turno = conversar.mensaje(sesion, contenido)
    if turno is None:
        return Decision(False, "sin_turno")
    texto = _texto_del_turno(turno, textos)
    return _publicar(remota_id, sesion, texto, responder, chatwoot, notificador)


def _estado_de(
    remota_id: str,
    sesion_conocida: str | None,
    estados: dict[str, EstadoBot],
    conversar: Conversar,
    responder: ResponderAgentBot,
) -> EstadoBot | None:
    """Estado de la conversación. Sin estado en memoria, arma uno: con la sesión que ya conoce la
    bandeja o, tras un reinicio, una sesión nueva del motor sin saludo, con las etiquetas
    de Chatwoot.
    Si no se pueden leer las etiquetas, devuelve None: el bot no contesta ese mensaje y no guarda
    nada, así el siguiente lo reintenta."""
    if remota_id in estados:
        return estados[remota_id]
    etiquetas = responder.leer_etiquetas(remota_id)
    if etiquetas is None:
        return None
    estado = EstadoBot(
        motor=sesion_conocida or conversar.iniciar().id,
        wa_enviado=ETIQUETA_WHATSAPP in etiquetas,
        silenciada=ETIQUETA_HUMANO in etiquetas,
    )
    estados[remota_id] = estado
    return estado


def _atender_con_politica(
    remota_id: str,
    contenido: str,
    estados: dict[str, EstadoBot],
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    politica: PoliticaWhatsApp,
) -> Decision:
    sesion_conocida = chatwoot.remota_a_sesion.get(remota_id)
    estado = _estado_de(remota_id, sesion_conocida, estados, conversar, responder)
    if estado is None:
        return Decision(False, "error_chatwoot")
    if estado.silenciada:
        return Decision(False, "atiende_agente")
    sesion = sesion_conocida or estado.motor
    if estado.cerrada:
        estado.motor = conversar.iniciar().id
        estado.cerrada = False
    turno = conversar.mensaje(estado.motor, contenido)
    if turno is None:
        return Decision(False, "sin_turno")
    estado.cerrada = turno.estado in ("derivada", "cierre")
    if turno.respuesta.clave == TEXTO_CONTACTO and estado.wa_enviado:
        # Ya se derivó a WhatsApp: no se piden datos otra vez; se repite el enlace del mismo motivo.
        estado.cerrada = True
        enlace = politica.enlace(remota_id, estado.motivo_wa)
        return _publicar(remota_id, sesion, enlace, responder, chatwoot, notificador)
    texto = _texto_del_turno(turno, textos)
    motivo = MOTIVO_POR_CLAVE.get(turno.respuesta.clave)
    if motivo is not None and motivo in politica.motivos:
        estado.wa_enviado = True
        estado.motivo_wa = motivo
        enlace = politica.enlace(remota_id, motivo)
        return _publicar(
            remota_id,
            sesion,
            f"{texto}\n{enlace}".strip(),
            responder,
            chatwoot,
            notificador,
            etiqueta=ETIQUETA_WHATSAPP,
        )
    return _publicar(remota_id, sesion, texto, responder, chatwoot, notificador)


def _publicar(
    remota_id: str,
    sesion: str,
    texto: str,
    responder: ResponderAgentBot,
    chatwoot: CanalChatwoot,
    notificador: _NotificadorLike,
    etiqueta: str | None = None,
) -> Decision:
    if not texto:
        return Decision(False, "sin_texto")
    mensaje_id = responder.responder(remota_id, texto)
    if mensaje_id is None:
        return Decision(False, "error_chatwoot")
    if etiqueta is not None:
        responder.etiquetar(remota_id, etiqueta)
    chatwoot.registrar_mensaje_operador(remota_id, texto, mensaje_id=mensaje_id)
    notificador.notificar(sesion, {"id": mensaje_id, "texto": texto})
    return Decision(True, "derivado" if etiqueta is not None else "respondio")


def registrar_ruta_agent_bot(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwoot,
    responder: ResponderAgentBot,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    politica: PoliticaWhatsApp | None = None,
    *,
    ahora: Callable[[], float] = time.time,
) -> None:
    """Cerrado por defecto: sin CHATWOOT_AGENT_BOT_SECRET la ruta no se monta."""
    if not secreto:
        log.error("agent bot sin CHATWOOT_AGENT_BOT_SECRET: /api/asistente/agent-bot no se monta")
        return
    estados: dict[str, EstadoBot] = {}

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
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JSONResponse({"ok": False}, status_code=400)
        respondio = procesar_evento(
            evento, conversar, chatwoot, responder, textos, notificador, politica, estados
        )
        return JSONResponse({"ok": True, "respondio": respondio})


def registrar_agent_bot_si_hay(
    router: APIRouter,
    secreto: str,
    conversar: Conversar,
    chatwoot: CanalChatwoot | None,
    responder: ResponderAgentBot | None,
    textos: dict[str, str],
    notificador: _NotificadorLike,
    politica: PoliticaWhatsApp | None = None,
) -> None:
    """Sin bandeja o sin agente configurado, no hay endpoint del bot."""
    if chatwoot is None or responder is None:
        return
    registrar_ruta_agent_bot(
        router, secreto, conversar, chatwoot, responder, textos, notificador, politica
    )
