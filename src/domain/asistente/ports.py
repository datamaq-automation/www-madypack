# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/ports.py
"""Puertos de servicios externos del asistente (SPEC 20)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from src.domain.asistente.entities import Conversacion, EstadoBot
from src.domain.asistente.services.imagenes import ImagenRGBA
from src.domain.asistente.value_objects import MensajeOperador, Slots, TomaDeTurno


class CotizadorDePedidoGateway(Protocol):
    def precio(self, slots: Slots) -> Decimal | None:
        """Precio total del pedido en ARS sin IVA, calculado por el motor de precios con los
        slots ya validados. None si el pedido no tiene precio. Nunca lanza."""
        ...


class EstadoChatwootRepository(Protocol):
    """Estado de Chatwoot que comparten todos los procesos del servicio (T9a): vínculos
    conversación↔sesión y mensajes de operador pendientes para el widget. Vive en la base, no en
    memoria, para que un worker vea lo que escribió otro."""

    def vincular(self, sesion_id: str, remota_id: str, source_id: str) -> None:
        """Guarda el vínculo de la sesión con su conversación y su contacto de Chatwoot."""
        ...

    def remota_de(self, sesion_id: str) -> str | None: ...

    def source_de(self, sesion_id: str) -> str | None: ...

    def sesion_de(self, remota_id: str) -> str | None: ...

    def encolar(self, sesion_id: str, mensaje: MensajeOperador) -> bool:
        """Deja el mensaje pendiente para el widget. False si `mensaje.id` ya estaba (dedupe)."""
        ...

    def entrantes(self, sesion_id: str, desde: int) -> tuple[list[MensajeOperador], int]:
        """Mensajes pendientes desde el cursor `desde` y el cursor siguiente."""
        ...


class CanalChatwootGateway(Protocol):
    """Puerto para sincronizar conversaciones del asistente con Chatwoot."""

    @property
    def estado(self) -> EstadoChatwootRepository:
        """Vínculos y pendientes compartidos (solo lectura del puerto)."""
        ...

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        """Crea contacto anónimo y conversación en Chatwoot; devuelve el id remoto."""
        ...

    def enviar_mensaje(self, sesion_id: str, contenido: str, *, tipo: str = "incoming") -> bool:
        """Registra un mensaje del visitante o del bot en la conversación de Chatwoot, y la crea
        si es el primero. False si no se pudo entregar."""
        ...

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> bool:
        """Adjunta un clip WAV en la conversación de Chatwoot para escucha del asesor; la crea si
        hace falta. False si no se pudo entregar."""
        ...

    def actualizar_contacto(
        self,
        sesion_id: str,
        *,
        nombre: str,
        email: str,
        celular: str,
        atributos: Mapping[str, object] | None = None,
    ) -> None:
        """Actualiza los datos de contacto y atributos de la sesión en Chatwoot."""
        ...

    def registrar_mensaje_operador(
        self, conversacion_remota_id: str, contenido: str, *, mensaje_id: str, pasos: str = ""
    ) -> str | None:
        """Almacena un mensaje de operador por webhook y devuelve el sesion_id si es nuevo."""
        ...

    def mensajes_operador(
        self, sesion_id: str, *, desde: int = 0
    ) -> tuple[list[MensajeOperador], int]:
        """Devuelve mensajes nuevos de operador desde el cursor `desde` y el siguiente cursor."""
        ...


class ResponderAgentBotGateway(Protocol):
    """Puerto por el que MadyBot, como Agent Bot, responde en una conversación de Chatwoot."""

    def responder(self, conversacion_remota_id: str, contenido: str) -> str | None:
        """Publica la respuesta del bot y devuelve el id del mensaje creado. None: no se sabe si
        llegó. Si es seguro que no, lanza `PublicacionRechazada`."""
        ...

    def etiquetar(self, conversacion_remota_id: str, etiqueta: str) -> None:
        """Agrega una etiqueta a la conversación (estado del bot que sobrevive reinicios)."""
        ...

    def leer_etiquetas(self, conversacion_remota_id: str) -> frozenset[str] | None:
        """Etiquetas actuales de la conversación, o None si no se pudieron leer."""
        ...

    def tiene_persona(self, conversacion_remota_id: str, limite_seg: float) -> bool | None:
        """Si ahora la atiende una persona asignada, o None si no se pudo leer en `limite_seg`."""
        ...


class EstadosBotRepository(Protocol):
    """Estado del Agent Bot por conversación. En producción lo comparten todos los procesos."""

    def obtener(self, remota_id: str) -> EstadoBot | None: ...

    def guardar(self, remota_id: str, estado: EstadoBot) -> None:
        """Guarda el estado sin borrar un silencio ya puesto: pudo ponerlo otro proceso."""
        ...

    def silenciar(self, remota_id: str) -> bool:
        """Calla al bot en la conversación, en una sola operación. False si ya estaba callado."""
        ...


class TurnosBotRepository(Protocol):
    """Mensajes de Chatwoot que el bot atiende o ya atendió, compartidos entre procesos. Solo ids.

    `dueno` identifica a quien tomó el mensaje: nadie más lo puede cerrar ni soltar. Un turno sin
    cerrar vence solo, por si el proceso se cortó."""

    def tomar(self, remota_id: str, mensaje_id: str, dueno: str) -> TomaDeTurno:
        """Toma el mensaje, en una sola operación, o dice por qué no se puede."""
        ...

    def hay_posterior(self, remota_id: str, mensaje_id: str) -> bool:
        """Si ya se atendió un mensaje de la conversación enviado después de este."""
        ...

    def terminar(self, mensaje_id: str, dueno: str) -> None:
        """Marca el mensaje como atendido: un reenvío ya no se contesta."""
        ...

    def soltar(self, mensaje_id: str, dueno: str) -> None:
        """Olvida un mensaje tomado y sin terminar, para que un reenvío se pueda atender."""
        ...

    def reabrir(self, mensaje_id: str, dueno: str) -> None:
        """Olvida un mensaje ya anotado cuya respuesta seguro no salió."""
        ...

    def tomar_conversacion(self, remota_id: str, dueno: str, espera_seg: float = 0) -> bool:
        """Un mensaje a la vez por conversación. Espera hasta `espera_seg` a que se libere; False
        si sigue tomada. Un turno sin soltar vence solo."""
        ...

    def soltar_conversacion(self, remota_id: str, dueno: str) -> None: ...


class AvisosWidgetGateway(Protocol):
    """Puerto para avisarle al widget del visitante que hay un mensaje nuevo."""

    def notificar(self, sesion_id: str, payload: dict[str, str]) -> None: ...


class ConversacionesRepository(Protocol):
    def guardar(self, id: str, conversacion: Conversacion, momento: datetime) -> None:
        """Crea o reemplaza la conversación. Solo estado y datos del catálogo: sin texto libre."""
        ...

    def obtener(self, id: str) -> Conversacion | None: ...

    def registrar_no_entendido(self, texto: str, momento: datetime) -> None:
        """Guarda un mensaje no entendido, ya enmascarado, sin id de conversación ni IP."""
        ...


class ImagenFlexoGateway(Protocol):
    """Puerto para decodificar raster/SVG/PDF y codificar PNG en memoria."""

    def decodificar(self, datos: bytes) -> ImagenRGBA: ...

    def codificar_png(self, imagen: ImagenRGBA) -> bytes: ...
