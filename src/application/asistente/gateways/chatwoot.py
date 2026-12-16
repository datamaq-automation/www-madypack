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


class EstadoChatwoot(Protocol):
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


class EstadoChatwootMemoria:
    """Estado en memoria: un solo proceso (tests y operación sin base)."""

    def __init__(self) -> None:
        self._remota: dict[str, str] = {}
        self._source: dict[str, str] = {}
        self._sesion: dict[str, str] = {}
        self._entrantes: dict[str, list[MensajeOperador]] = {}
        self._vistos: set[str] = set()

    def vincular(self, sesion_id: str, remota_id: str, source_id: str) -> None:
        self._remota[sesion_id] = remota_id
        self._source[sesion_id] = source_id
        self._sesion[remota_id] = sesion_id

    def remota_de(self, sesion_id: str) -> str | None:
        try:
            return self._remota[sesion_id]
        except KeyError:
            return None

    def source_de(self, sesion_id: str) -> str | None:
        try:
            return self._source[sesion_id]
        except KeyError:
            return None

    def sesion_de(self, remota_id: str) -> str | None:
        try:
            return self._sesion[remota_id]
        except KeyError:
            return None

    def encolar(self, sesion_id: str, mensaje: MensajeOperador) -> bool:
        if mensaje.id in self._vistos:
            return False
        self._vistos.add(mensaje.id)
        self._entrantes.setdefault(sesion_id, []).append(mensaje)
        return True

    def entrantes(self, sesion_id: str, desde: int) -> tuple[list[MensajeOperador], int]:
        lista = self._entrantes.get(sesion_id, [])
        inicio = max(0, min(desde, len(lista)))
        return list(lista[inicio:]), len(lista)


class CanalChatwoot(Protocol):
    """Puerto para sincronizar conversaciones del asistente con Chatwoot."""

    @property
    def estado(self) -> EstadoChatwoot:
        """Vínculos y pendientes compartidos (solo lectura del puerto)."""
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
    """Doble para tests y operación sin credenciales reales de Chatwoot. El estado compartido
    (vínculos y mensajes pendientes) va por `estado`: en memoria, o SQLite en producción."""

    def __init__(self, estado: EstadoChatwoot | None = None) -> None:
        self._estado: EstadoChatwoot = estado if estado is not None else EstadoChatwootMemoria()
        self.enviados: list[tuple[str, str, str]] = []
        self.audios: list[tuple[str, str, bytes]] = []
        self.contactos: dict[str, dict[str, object]] = {}
        self._remotas_creadas = 0

    @property
    def estado(self) -> EstadoChatwoot:
        return self._estado

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        remota_id = self._estado.remota_de(sesion_id)
        if remota_id is None:
            self._remotas_creadas += 1
            remota_id = f"cw-{self._remotas_creadas}"
            self._estado.vincular(sesion_id, remota_id, sesion_id)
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
        sesion_id = self._estado.sesion_de(conversacion_remota_id)
        if sesion_id is None or not contenido:
            return None
        mensaje = MensajeOperador(id=mensaje_id, conversacion_id=sesion_id, contenido=contenido)
        return sesion_id if self._estado.encolar(sesion_id, mensaje) else None

    def mensajes_operador(
        self, sesion_id: str, *, desde: int = 0
    ) -> tuple[list[MensajeOperador], int]:
        mensajes, total = self._estado.entrantes(sesion_id, desde)
        return mensajes, total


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
