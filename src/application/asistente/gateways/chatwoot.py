# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de integración con Chatwoot por API (sin SDK externo en el navegador)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class MensajeOperador:
    """Mensaje enviado por un operador humano desde Chatwoot hacia el widget."""

    id: str
    conversacion_id: str
    contenido: str


class CanalChatwoot(Protocol):
    """Puerto para sincronizar conversaciones del asistente con Chatwoot."""

    @property
    def remota_a_sesion(self) -> Mapping[str, str]:
        """Conversación de Chatwoot → sesión del asistente (solo lectura)."""
        ...

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        """Crea contacto anónimo y conversación en Chatwoot; devuelve el id remoto."""
        ...

    def enviar_mensaje(self, sesion_id: str, contenido: str, *, tipo: str = "incoming") -> None:
        """Registra un mensaje del visitante o del bot en la conversación de Chatwoot."""
        ...

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> None:
        """Adjunta un clip WAV en la conversación de Chatwoot para escucha del asesor."""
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
        self, conversacion_remota_id: str, contenido: str, *, mensaje_id: str
    ) -> str | None:
        """Almacena un mensaje de operador por webhook y devuelve el sesion_id si es nuevo."""
        ...

    def mensajes_operador(
        self, sesion_id: str, *, desde: int = 0
    ) -> tuple[list[MensajeOperador], int]:
        """Devuelve mensajes nuevos de operador desde el cursor `desde` y el siguiente cursor."""
        ...


class BuzonChatwootEnMemoria:
    """Doble en memoria para tests y operación sin credenciales reales de Chatwoot."""

    def __init__(self) -> None:
        self.conversaciones: dict[str, str] = {}
        self.remota_a_sesion: dict[str, str] = {}
        self.enviados: list[tuple[str, str, str]] = []
        self.audios: list[tuple[str, str, bytes]] = []
        self.contactos: dict[str, dict[str, object]] = {}
        self._entrantes: dict[str, list[MensajeOperador]] = {}
        self._vistos: set[str] = set()

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        remota_id = self.conversaciones.get(sesion_id)
        if remota_id is None:
            remota_id = f"cw-{len(self.conversaciones) + 1}"
            self.conversaciones[sesion_id] = remota_id
            self.remota_a_sesion[remota_id] = sesion_id
        return remota_id

    def enviar_mensaje(self, sesion_id: str, contenido: str, *, tipo: str = "incoming") -> None:
        if contenido:
            self.enviados.append((sesion_id, tipo, contenido))

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> None:
        if audio_wav:
            self.audios.append((sesion_id, nombre, audio_wav))

    def actualizar_contacto(
        self,
        sesion_id: str,
        *,
        nombre: str,
        email: str,
        celular: str,
        atributos: Mapping[str, object] | None = None,
    ) -> None:
        self.contactos[sesion_id] = {
            "nombre": nombre,
            "email": email,
            "celular": celular,
            "atributos": dict(atributos or {}),
        }

    def registrar_mensaje_operador(
        self, conversacion_remota_id: str, contenido: str, *, mensaje_id: str
    ) -> str | None:
        sesion_id = self.remota_a_sesion.get(conversacion_remota_id)
        if sesion_id is None or not contenido or mensaje_id in self._vistos:
            return None
        self._vistos.add(mensaje_id)
        self._entrantes.setdefault(sesion_id, []).append(
            MensajeOperador(id=mensaje_id, conversacion_id=sesion_id, contenido=contenido)
        )
        return sesion_id

    def mensajes_operador(
        self, sesion_id: str, *, desde: int = 0
    ) -> tuple[list[MensajeOperador], int]:
        lista = self._entrantes.get(sesion_id, [])
        inicio = max(0, min(desde, len(lista)))
        return list(lista[inicio:]), len(lista)


class ResponderAgentBot(Protocol):
    """Puerto por el que MadyBot, como Agent Bot, responde en una conversación de Chatwoot."""

    def responder(self, conversacion_remota_id: str, contenido: str) -> str | None:
        """Publica la respuesta del bot y devuelve el id del mensaje creado, o None si falló."""
        ...

    def etiquetar(self, conversacion_remota_id: str, etiqueta: str) -> None:
        """Agrega una etiqueta a la conversación (estado del bot que sobrevive reinicios)."""
        ...

    def leer_etiquetas(self, conversacion_remota_id: str) -> frozenset[str] | None:
        """Etiquetas actuales de la conversación, o None si no se pudieron leer."""
        ...
