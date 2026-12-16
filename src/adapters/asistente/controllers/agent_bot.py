# SPDX-License-Identifier: AGPL-3.0-or-later
"""Endpoint del Agent Bot «MadyBot» en Chatwoot (T6b): firma, motor y enlace de WhatsApp."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from adapters.asistente.gateways.chatwoot_http import verificar_firma_agent_bot
from application.asistente.gateways.chatwoot import CanalChatwoot, ResponderAgentBot
from application.asistente.use_cases.conversar import Conversar, Turno

log = logging.getLogger("asistente.agent_bot")

ETIQUETA_WHATSAPP = "derivado_whatsapp"
# Clave del motor → motivo de la lista configurable (ASISTENTE_MOTIVOS_WHATSAPP).
MOTIVO_POR_CLAVE = {
    "derivar_pedido_del_cliente": "pedido_cliente",
    "derivar_fuera_de_catalogo": "fuera_de_catalogo",
    "derivar_sin_precio": "sin_precio",
    "derivar_no_entiende": "no_entiende",
    "precio": "precio_con_datos",
}
TEXTO_CONTACTO = "estado_contacto"


class _NotificadorLike(Protocol):
    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None: ...


@dataclass(frozen=True)
class PoliticaWhatsApp:
    """Qué motivos dan el enlace de WhatsApp de ventas, y cómo se arma el enlace (ref → URL)."""

    motivos: frozenset[str]
    enlace: Callable[[str], str]


@dataclass(frozen=True)
class ConfiguracionAgenteBot:
    """Lo que el router necesita para montar el Agent Bot: firma, respuesta y política."""

    secreto: str
    responder: ResponderAgentBot
    politica: PoliticaWhatsApp


@dataclass
class _Estado:
    motor: str
    wa_enviado: bool = False
    # El motor llegó a derivada o cierre: el próximo mensaje arranca una conversación nueva.
    cerrada: bool = False


@dataclass
class AgenteBot:
    conversar: Conversar
    chatwoot: CanalChatwoot
    responder: ResponderAgentBot
    textos: dict[str, str]
    notificador: _NotificadorLike
    politica: PoliticaWhatsApp
    _estados: dict[str, _Estado] = field(default_factory=dict, init=False)

    def atender(self, evento: dict[str, Any]) -> bool:
        """Atiende un evento. Devuelve True si el bot respondió al visitante."""
        if not _es_mensaje_del_visitante(evento):
            return False
        remota = str((evento.get("conversation") or {}).get("id", ""))
        texto = str(evento.get("content") or "").strip()
        sesion = self.chatwoot.remota_a_sesion.get(remota)
        if not remota or not texto or sesion is None:
            return False
        est = self._estados.setdefault(remota, _Estado(motor=sesion))
        if est.cerrada:
            est.motor = self.conversar.iniciar().id
            est.cerrada = False
        turno = self.conversar.mensaje(est.motor, texto)
        if turno is None:
            return False
        est.cerrada = turno.estado in ("derivada", "cierre")
        contenido, wa = self._contenido(turno, est, remota)
        return self._enviar(remota, sesion, contenido, wa=wa)

    def _contenido(self, turno: Turno, est: _Estado, remota: str) -> tuple[str, bool]:
        """Texto a mandar y si lleva el enlace de WhatsApp de ventas."""
        if turno.respuesta.clave == TEXTO_CONTACTO and est.wa_enviado:
            # Ya se derivó a WhatsApp: no se piden los datos otra vez, se repite el enlace.
            est.cerrada = True
            return self.politica.enlace(remota), True
        contenido = _texto(turno, self.textos)
        motivo = MOTIVO_POR_CLAVE.get(turno.respuesta.clave)
        if motivo is not None and motivo in self.politica.motivos:
            est.wa_enviado = True
            return f"{contenido}\n{self.politica.enlace(remota)}".strip(), True
        return contenido, False

    def _enviar(self, remota: str, sesion: str, contenido: str, *, wa: bool) -> bool:
        if not contenido:
            return False
        mensaje_id = self.responder.responder(remota, contenido)
        if mensaje_id is None:
            return False
        if wa:
            self.responder.etiquetar(remota, ETIQUETA_WHATSAPP)
        self.chatwoot.registrar_mensaje_operador(remota, contenido, mensaje_id=mensaje_id)
        self.notificador.notificar(sesion, {"id": mensaje_id, "texto": contenido})
        return True


def _es_mensaje_del_visitante(evento: dict[str, Any]) -> bool:
    return (
        evento.get("event") == "message_created"
        and evento.get("message_type") == "incoming"
        and (evento.get("sender") or {}).get("type") == "contact"
    )


def _texto(turno: Turno, textos: dict[str, str]) -> str:
    r = turno.respuesta
    return textos.get(r.clave, "").replace("{dato}", r.dato or "")


def registrar_ruta_agent_bot(
    router: APIRouter,
    agente: AgenteBot,
    secreto: str,
    *,
    ahora: Callable[[], float] = time.time,
) -> None:
    """Cerrado por defecto: sin CHATWOOT_AGENT_BOT_SECRET la ruta no se monta."""
    if not secreto:
        log.error("agent bot sin CHATWOOT_AGENT_BOT_SECRET: /api/asistente/agent-bot no se monta")
        return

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
        return JSONResponse({"ok": True, "respondio": agente.atender(evento)})


def registrar_agent_bot_si_hay(
    router: APIRouter,
    configuracion: ConfiguracionAgenteBot | None,
    conversar: Conversar,
    chatwoot: CanalChatwoot | None,
    textos: dict[str, str],
    notificador: _NotificadorLike,
) -> None:
    """Sin bandeja o sin configuración del agente, no hay endpoint del bot."""
    if chatwoot is None or configuracion is None:
        return
    agente = AgenteBot(
        conversar, chatwoot, configuracion.responder, textos, notificador, configuracion.politica
    )
    registrar_ruta_agent_bot(router, agente, configuracion.secreto)
