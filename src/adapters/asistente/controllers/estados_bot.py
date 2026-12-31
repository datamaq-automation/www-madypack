# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/controllers/estados_bot.py
"""Estado del Agent Bot por conversación (T9a): en memoria o compartido por la base SQLite.

Un worker que atiende el inicio y otro que atiende el mensaje tienen que leer el mismo estado,
por eso el estado se lee por el puerto `EstadosBotRepository` y no de un diccionario.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from src.adapters.asistente.controllers.metricas import ContadoresController
from src.domain.asistente.entities import EstadoBot
from src.domain.asistente.ports import EstadosBotRepository, TurnosBotRepository
from src.domain.asistente.value_objects import TomaDeTurno


class AlmacenDatosBotController(Protocol):
    """Datos del estado del bot como JSON por conversación (la base SQLite en producción)."""

    def leer(self, remota_id: str) -> dict[str, Any] | None: ...

    def guardar(self, remota_id: str, datos: dict[str, Any]) -> None:
        """Reemplaza los datos, salvo `silenciada`: si ya estaba en verdadero, queda así."""
        ...

    def silenciar(self, remota_id: str, inicial: dict[str, Any]) -> bool:
        """Pone `silenciada` en una sola operación; sin datos, usa `inicial`. False si ya estaba."""
        ...


class _AlmacenDatosMemoria:
    def __init__(self) -> None:
        self._datos: dict[str, dict[str, Any]] = {}
        self._cerrojo = threading.Lock()

    def leer(self, remota_id: str) -> dict[str, Any] | None:
        return dict(self._datos[remota_id]) if remota_id in self._datos else None

    def guardar(self, remota_id: str, datos: dict[str, Any]) -> None:
        with self._cerrojo:
            callada = self._datos.get(remota_id, {}).get("silenciada", False)
            self._datos[remota_id] = {**datos, "silenciada": callada or datos["silenciada"]}

    def silenciar(self, remota_id: str, inicial: dict[str, Any]) -> bool:
        with self._cerrojo:
            datos = self._datos.setdefault(remota_id, {**inicial, "silenciada": False})
            nueva = not datos["silenciada"]
            datos["silenciada"] = True
            return nueva


class EstadosBotSobreAlmacenController:
    """Estado del bot sobre un almacén compartido: se lee y se guarda como JSON."""

    def __init__(self, almacen: AlmacenDatosBotController) -> None:
        self._almacen = almacen

    def obtener(self, remota_id: str) -> EstadoBot | None:
        datos = self._almacen.leer(remota_id)
        return None if datos is None else EstadoBot(**datos)

    def guardar(self, remota_id: str, estado: EstadoBot) -> None:
        datos = asdict(estado)
        self._almacen.guardar(remota_id, datos)

    def silenciar(self, remota_id: str) -> bool:
        inicial = EstadoBot(motor="", silenciada=True)
        return self._almacen.silenciar(remota_id, asdict(inicial))


class EstadosBotMemoriaController(EstadosBotSobreAlmacenController):
    """Estado en memoria del proceso (tests y operación sin base)."""

    def __init__(self) -> None:
        super().__init__(_AlmacenDatosMemoria())


class TurnosBotMemoriaController:
    """Turnos en memoria del proceso (tests y operación sin base). No vencen: si el proceso se
    corta, se pierden con él."""

    def __init__(self) -> None:
        self._cerrojo = threading.Lock()
        self._duenos: dict[str, str] = {}
        self._terminados: set[str] = set()
        self._de: dict[str, str] = {}
        self._conversaciones: dict[str, str] = {}

    def tomar(self, remota_id: str, mensaje_id: str, dueno: str) -> TomaDeTurno:
        with self._cerrojo:
            if mensaje_id in self._terminados:
                return TomaDeTurno.ATENDIDO
            if mensaje_id in self._duenos:
                return TomaDeTurno.OCUPADO
            self._duenos[mensaje_id] = dueno
            self._de[mensaje_id] = remota_id
            return TomaDeTurno.TOMADO

    def hay_posterior(self, remota_id: str, mensaje_id: str) -> bool:
        if not mensaje_id.isdigit():
            return False
        with self._cerrojo:
            return any(
                self._de.get(otro) == remota_id and otro.isdigit() and int(otro) > int(mensaje_id)
                for otro in self._terminados
            )

    def terminar(self, mensaje_id: str, dueno: str) -> None:
        with self._cerrojo:
            if self._duenos.get(mensaje_id) == dueno:
                self._terminados.add(mensaje_id)

    def soltar(self, mensaje_id: str, dueno: str) -> None:
        with self._cerrojo:
            if self._duenos.get(mensaje_id) == dueno and mensaje_id not in self._terminados:
                del self._duenos[mensaje_id]

    def reabrir(self, mensaje_id: str, dueno: str) -> None:
        with self._cerrojo:
            if self._duenos.get(mensaje_id) == dueno:
                self._terminados.discard(mensaje_id)
                del self._duenos[mensaje_id]

    def tomar_conversacion(self, remota_id: str, dueno: str, espera_seg: float = 0) -> bool:
        """No espera: con un solo proceso, la fila de la ruta ya ordena los mensajes."""
        with self._cerrojo:
            return self._conversaciones.setdefault(remota_id, dueno) == dueno

    def soltar_conversacion(self, remota_id: str, dueno: str) -> None:
        with self._cerrojo:
            if self._conversaciones.get(remota_id) == dueno:
                del self._conversaciones[remota_id]


@dataclass(frozen=True)
class EstadoCompartidoBotController:
    """Estado, contadores y turnos del Agent Bot que comparten todos los procesos del servicio."""

    estados: EstadosBotRepository
    contadores: ContadoresController
    turnos: TurnosBotRepository
