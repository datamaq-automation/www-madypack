# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/use_cases/agent_bot.py
"""Casos de uso del Agent Bot «MadyBot»: cuándo responde, deriva a WhatsApp, calla o reabre.

Reciben la conversación de Chatwoot y el texto ya leídos del evento. Quién escribió y si el evento
se atiende lo resuelve la entrada (la ruta), que conoce el formato de Chatwoot.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, fields, replace
from functools import partial
from typing import Final

from src.application.asistente.dtos.conversacion import DecisionBotResponse, TurnoResponse
from src.application.asistente.use_cases.conversar import ConversarUseCase
from src.domain.asistente.entities import EstadoBot, texto_de_respuesta
from src.domain.asistente.exceptions import PublicacionRechazada
from src.domain.asistente.ports import (
    AvisosWidgetGateway,
    CanalChatwootGateway,
    EstadosBotRepository,
    ResponderAgentBotGateway,
    TurnosBotRepository,
)
from src.domain.asistente.value_objects import PoliticaWhatsApp, TomaDeTurno

ETIQUETA_WHATSAPP: Final = "derivado_whatsapp"
ETIQUETA_HUMANO: Final = "atiende_agente"
TEXTO_CONTACTO: Final = "estado_contacto"
# Clave del motor → motivo de la lista configurable (ASISTENTE_MOTIVOS_WHATSAPP).
MOTIVO_POR_CLAVE: Final[Mapping[str, str]] = {
    "derivar_pedido_del_cliente": "pedido_cliente",
    "derivar_fuera_de_catalogo": "fuera_de_catalogo",
    "derivar_sin_precio": "sin_precio",
    "derivar_no_entiende": "no_entiende",
    "precio": "precio_con_datos",
    "califica": "calificado",
}
log = logging.getLogger("asistente.agent_bot")

# Lectura de la asignación antes de publicar. Una sola llamada de Chatwoot ronda los 0,1 s: 1 s
# sobra; y el turno entero tiene que dejar tiempo para publicar antes de los 5 s en que corta.
LIMITE_LECTURA_SEG: Final = 1.0

OCUPADO: Final = "ocupado"
RECHAZADA: Final = "rechazada"  # Chatwoot no la recibió: se deshace todo y se pide el reenvío
MOTIVO_POR_TOMA: Final[Mapping[TomaDeTurno, str]] = {
    TomaDeTurno.OCUPADO: OCUPADO,
    TomaDeTurno.ATENDIDO: "repetido",
}


def _contar_orden(decision: DecisionBotResponse, tarde: bool) -> DecisionBotResponse:
    """Cuenta el mensaje que se atiende después de otro enviado más tarde. Sin ids ni texto."""
    if not tarde or decision.reintentar:
        return decision
    log.warning("agent bot: orden caso=invertido")
    return replace(decision, pasos=(*decision.pasos, "orden_invertido"))


@dataclass(slots=True)
class _Entrante:
    """Un mensaje del visitante y quién lo tomó. Sin `id` no hay cómo reconocer un reenvío."""

    remota_id: str
    contenido: str
    id: str
    dueno: str
    asignada: bool = False  # según el evento, ya tiene una persona asignada
    queda: Callable[[], float] | None = None  # segundos que quedan para leer antes de publicar
    publicado: bool = False


@contextmanager
def _deshacer_si_no_sale(
    conversar: ConversarUseCase, entrante: _Entrante, turno: TurnoResponse
) -> Iterator[None]:
    """El motor ya avanzó: si algo falla antes de publicar, vuelve atrás para el reenvío."""
    try:
        yield
    except Exception:
        if not entrante.publicado:
            conversar.deshacer(turno)
        raise


def _no_salio(motivo: str, etiqueta: str | None) -> bool:
    """Seguro que no llegó, o no se sabe y llevaba el enlace: que se pueda volver a pedir."""
    return motivo == RECHAZADA or (motivo == "error_chatwoot" and etiqueta is not None)


def _reponer(estado: EstadoBot, anterior: EstadoBot) -> None:
    for campo in fields(EstadoBot):
        setattr(estado, campo.name, getattr(anterior, campo.name))


class SilenciarBotUseCase:
    """Una persona del equipo escribió en la conversación: el bot calla en ella."""

    def __init__(self, responder: ResponderAgentBotGateway, estados: EstadosBotRepository) -> None:
        self._responder = responder
        self._estados = estados

    def execute(self, remota_id: str) -> DecisionBotResponse:
        if remota_id and self._estados.silenciar(remota_id):
            self._responder.etiquetar(remota_id, ETIQUETA_HUMANO)
        return DecisionBotResponse(False, "agente_humano")


class ResponderVisitanteUseCase:
    """Responde un mensaje del visitante, o decide no hacerlo.

    Sin `politica`: derivada = silencio, sin enlace de WhatsApp.
    Con `politica`: al derivar por un motivo de la lista manda el enlace de ventas y la etiqueta,
    y sigue atendiendo en una conversación nueva del motor.

    Cada mensaje se contesta a lo sumo una vez: su id se toma antes de atenderlo y queda como
    atendido, con el estado ya guardado, justo antes de publicar. Si algo falla antes, se suelta y
    el reenvío de Chatwoot se puede atender; después no se suelta nunca.
    Si el proceso se corta entre anotarlo y publicar, ese mensaje queda sin respuesta.
    Si Chatwoot rechaza la publicación, todo vuelve atrás y el reenvío la contesta. Si no se sabe
    si llegó, no se reenvía; y si llevaba el enlace, la conversación vuelve al paso anterior, para
    que el siguiente mensaje de la persona lo pueda traer.
    """

    def __init__(
        self,
        conversar: ConversarUseCase,
        chatwoot: CanalChatwootGateway,
        responder: ResponderAgentBotGateway,
        avisos: AvisosWidgetGateway,
        estados: EstadosBotRepository,
        turnos: TurnosBotRepository,
        *,
        textos: Mapping[str, str],
        politica: PoliticaWhatsApp | None,
    ) -> None:
        self._conversar = conversar
        self._chatwoot = chatwoot
        self._responder = responder
        self._avisos = avisos
        self._estados = estados
        self._turnos = turnos
        self._textos = textos
        self._politica = politica

    def execute(
        self,
        remota_id: str,
        contenido: str,
        mensaje_id: str,
        espera_seg: float = 0,
        *,
        asignada: bool = False,
        queda: Callable[[], float] | None = None,
    ) -> DecisionBotResponse:
        """`espera_seg`: cuánto puede esperar a que termine el mensaje anterior."""
        entrante = _Entrante(remota_id, contenido, mensaje_id, uuid.uuid4().hex, asignada, queda)
        if mensaje_id:
            toma = self._turnos.tomar(remota_id, mensaje_id, entrante.dueno)
            if toma is not TomaDeTurno.TOMADO:
                ocupado = toma is TomaDeTurno.OCUPADO
                return DecisionBotResponse(False, MOTIVO_POR_TOMA[toma], reintentar=ocupado)
        try:
            decision = self._atender_en_turno(entrante, espera_seg)
        except Exception:
            if not entrante.publicado:
                self._turnos.soltar(mensaje_id, entrante.dueno)
            raise
        if decision.reintentar:
            olvidar = self._turnos.reabrir if decision.motivo == RECHAZADA else self._turnos.soltar
            olvidar(mensaje_id, entrante.dueno)
        elif not entrante.publicado:  # publicado ya quedó anotado
            self._terminar(entrante)
        return decision

    def _tiene_persona(self, entrante: _Entrante) -> bool | None:
        limite = LIMITE_LECTURA_SEG
        if entrante.queda is not None:
            limite = min(limite, entrante.queda())
        if limite <= 0:  # ya no hay tiempo: no se lee
            return None
        return self._responder.tiene_persona(entrante.remota_id, limite)

    def _atender_en_turno(self, entrante: _Entrante, espera_seg: float) -> DecisionBotResponse:
        """El estado se lee y se guarda entero: dos mensajes de la misma conversación no pueden
        atenderse a la vez, tampoco en procesos distintos."""
        if not self._turnos.tomar_conversacion(entrante.remota_id, entrante.dueno, espera_seg):
            return DecisionBotResponse(False, OCUPADO, reintentar=True)
        try:
            tarde = self._turnos.hay_posterior(entrante.remota_id, entrante.id)
            return _contar_orden(self._atender(entrante), tarde)
        finally:
            self._turnos.soltar_conversacion(entrante.remota_id, entrante.dueno)

    def _terminar(self, entrante: _Entrante) -> None:
        """Si no se puede anotar, el id sigue tomado: un reenvío no repite la respuesta."""
        try:
            self._turnos.terminar(entrante.id, entrante.dueno)
        except Exception:
            log.exception("agent bot: no se pudo anotar como atendido el mensaje %s", entrante.id)

    def _atender(self, entrante: _Entrante) -> DecisionBotResponse:
        # Sin correr el motor: lo que se le escribe a una persona no avanza el pedido. No se guarda:
        # al desasignarla o devolverla a pendiente, el bot vuelve a contestar.
        if entrante.asignada:
            return DecisionBotResponse(False, "atiende_agente")
        sesion = self._chatwoot.estado.sesion_de(entrante.remota_id)
        if self._politica is None:
            return self._sin_politica(entrante, sesion)
        estado = self._estado_de(entrante.remota_id, sesion)
        if estado is None:  # todavía no pasó nada: que Chatwoot lo reenvíe
            return DecisionBotResponse(False, "error_chatwoot", reintentar=True)
        decision = self._con_politica(entrante, sesion, estado, self._politica)
        self._estados.guardar(entrante.remota_id, estado)
        return decision

    def _sin_politica(self, entrante: _Entrante, sesion: str | None) -> DecisionBotResponse:
        if sesion is None:
            return DecisionBotResponse(False, "sin_sesion")
        estado = self._conversar.estado_actual(sesion)
        if estado is None:
            return DecisionBotResponse(False, "sin_estado")
        if estado == "derivada":  # la atiende la bandeja
            return DecisionBotResponse(False, "derivada")
        turno = self._conversar.mensaje(sesion, entrante.contenido)
        if turno is None:
            return DecisionBotResponse(False, "sin_turno")
        with _deshacer_si_no_sale(self._conversar, entrante, turno):
            texto = self._texto_del_turno(turno)
            decision = self._publicar(entrante, sesion, texto, pasos=turno.pasos)
        if decision.motivo == RECHAZADA:
            self._conversar.deshacer(turno)
        return decision

    def _estado_de(self, remota_id: str, sesion: str | None) -> EstadoBot | None:
        """Estado de la conversación. Si no hay uno guardado, arma uno: con la sesión que ya conoce
        la bandeja o, tras un reinicio, una sesión nueva del motor sin saludo, con las etiquetas de
        Chatwoot.
        Si no se pueden leer las etiquetas, devuelve None: el bot no contesta ese mensaje y no
        guarda nada, así el siguiente lo reintenta."""
        existente = self._estados.obtener(remota_id)
        if existente is not None:
            return existente
        etiquetas = self._responder.leer_etiquetas(remota_id)
        if etiquetas is None:
            return None
        estado = EstadoBot(
            motor=sesion or self._conversar.iniciar().id,
            wa_enviado=ETIQUETA_WHATSAPP in etiquetas,
            silenciada=ETIQUETA_HUMANO in etiquetas,
        )
        self._estados.guardar(remota_id, estado)
        return estado

    def _con_politica(
        self,
        entrante: _Entrante,
        sesion_conocida: str | None,
        estado: EstadoBot,
        politica: PoliticaWhatsApp,
    ) -> DecisionBotResponse:
        if estado.silenciada:
            return DecisionBotResponse(False, "atiende_agente")
        anterior = replace(estado)
        sesion = sesion_conocida or estado.motor
        if estado.cerrada:
            estado.motor = self._conversar.iniciar().id
            estado.cerrada = False
        turno = self._conversar.mensaje(estado.motor, entrante.contenido)
        if turno is None:
            return DecisionBotResponse(False, "sin_turno")
        with _deshacer_si_no_sale(self._conversar, entrante, turno):
            texto, etiqueta = self._respuesta(entrante.remota_id, turno, estado, politica)
            # Una persona pudo tomar la conversación mientras se armaba la respuesta.
            actual = self._estados.obtener(entrante.remota_id)
            if actual is not None and actual.silenciada:
                return DecisionBotResponse(False, "atiende_agente")
            guardar = partial(self._estados.guardar, entrante.remota_id, estado)
            decision = self._publicar(entrante, sesion, texto, etiqueta, turno.pasos, guardar)
        if decision.motivo == "atiende_agente":  # el enlace no salió
            estado.wa_enviado, estado.motivo_wa = anterior.wa_enviado, anterior.motivo_wa
        elif _no_salio(decision.motivo, etiqueta):  # lo que anotaba no vale
            self._conversar.deshacer(turno)
            _reponer(estado, anterior)
        return decision

    def _respuesta(
        self, remota_id: str, turno: TurnoResponse, estado: EstadoBot, politica: PoliticaWhatsApp
    ) -> tuple[str, str | None]:
        """Texto y etiqueta de la respuesta. Anota en `estado` si derivó y si quedó cerrada."""
        estado.cerrada = turno.estado in ("derivada", "cierre") and not turno.sigue
        clave = turno.respuesta.clave
        if clave == TEXTO_CONTACTO and estado.wa_enviado:
            # Ya se derivó a WhatsApp: no se piden datos otra vez; se repite el enlace del mismo
            # motivo.
            estado.cerrada = True
            return politica.enlace(remota_id, estado.motivo_wa), None
        texto = self._texto_del_turno(turno)
        motivo = MOTIVO_POR_CLAVE.get(clave)
        if motivo is None or motivo not in politica.motivos:
            return texto, None
        estado.wa_enviado = True
        estado.motivo_wa = motivo
        # Solo quien califica lleva el pedido escrito: valores del catálogo, sin datos personales.
        pedido = {"resumen": turno.respuesta.dato or ""} if motivo == "calificado" else {}
        enlace = politica.enlace(remota_id, motivo, **pedido)
        return f"{texto}\n{enlace}".strip(), ETIQUETA_WHATSAPP

    def _texto_del_turno(self, turno: TurnoResponse) -> str:
        return texto_de_respuesta(turno.respuesta, self._textos)

    def _publicar(
        self,
        entrante: _Entrante,
        sesion: str,
        texto: str,
        etiqueta: str | None = None,
        pasos: tuple[str, ...] = (),
        antes: Callable[[], None] | None = None,
    ) -> DecisionBotResponse:
        if not texto:
            return DecisionBotResponse(False, "sin_texto")
        remota_id = entrante.remota_id
        # La pudieron asignar mientras esperaba o se armaba la respuesta. Si no se puede leer a
        # tiempo, sale: al llegar no tenía a nadie y reintentar avanzaría dos veces el motor.
        if self._tiene_persona(entrante):
            return DecisionBotResponse(False, "atiende_agente")
        # Todo lo que no se puede perder se anota antes: después de publicar el proceso puede morir.
        if antes is not None:
            antes()
        entrante.publicado = True
        self._terminar(entrante)
        try:
            mensaje_id = self._responder.responder(remota_id, texto)
        except PublicacionRechazada:
            entrante.publicado = False
            return DecisionBotResponse(False, RECHAZADA, reintentar=True)
        if mensaje_id is None:  # pudo salir igual (tiempo agotado): no se reintenta
            return DecisionBotResponse(False, "error_chatwoot")
        if etiqueta is not None:
            self._responder.etiquetar(remota_id, etiqueta)
        self._chatwoot.registrar_mensaje_operador(
            remota_id, texto, mensaje_id=mensaje_id, pasos=",".join(pasos)
        )
        self._avisos.notificar(sesion, {"id": mensaje_id, "texto": texto})
        motivo = "derivado" if etiqueta is not None else "respondio"
        return DecisionBotResponse(True, motivo, pasos=pasos)
