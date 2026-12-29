# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/chatwoot_memoria.py
"""Implementaciones en memoria de los puertos de Chatwoot."""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.asistente.ports import EstadoChatwootRepository
from src.domain.asistente.value_objects import MensajeOperador


class EstadoChatwootMemoriaGateway:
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


class BuzonChatwootMemoriaGateway:
    """Doble para tests y operación sin credenciales reales de Chatwoot. El estado compartido
    (vínculos y mensajes pendientes) va por `estado`: en memoria, o SQLite en producción."""

    def __init__(self, estado: EstadoChatwootRepository | None = None) -> None:
        self._estado: EstadoChatwootRepository = (
            estado if estado is not None else EstadoChatwootMemoriaGateway()
        )
        self.enviados: list[tuple[str, str, str]] = []
        self.audios: list[tuple[str, str, bytes]] = []
        self.contactos: dict[str, dict[str, object]] = {}
        self._remotas_creadas = 0

    @property
    def estado(self) -> EstadoChatwootRepository:
        return self._estado

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        remota_id = self._estado.remota_de(sesion_id)
        if remota_id is None:
            self._remotas_creadas += 1
            remota_id = f"cw-{self._remotas_creadas}"
            self._estado.vincular(sesion_id, remota_id, sesion_id)
        return remota_id

    def enviar_mensaje(self, sesion_id: str, contenido: str, *, tipo: str = "incoming") -> bool:
        if contenido:
            self.iniciar_conversacion(sesion_id)
            self.enviados.append((sesion_id, tipo, contenido))
        return True

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> bool:
        if audio_wav:
            self.iniciar_conversacion(sesion_id)
            self.audios.append((sesion_id, nombre, audio_wav))
        return True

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
