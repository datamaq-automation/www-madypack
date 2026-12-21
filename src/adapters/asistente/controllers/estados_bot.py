# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/controllers/estados_bot.py
"""Estado del Agent Bot por conversación (T9a): en memoria o compartido por la base SQLite.

Un worker que atiende el inicio y otro que atiende el mensaje tienen que leer el mismo estado,
por eso el controlador habla con el puerto `EstadosBotController` y no con un diccionario.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol

from src.adapters.asistente.controllers.metricas import ContadoresController


@dataclass
class EstadoBotController:
    """Estado del bot en una conversación de Chatwoot, con política de WhatsApp."""

    motor: str
    wa_enviado: bool = False
    motivo_wa: str = "desconocido"
    # El motor llegó a derivada o cierre: el próximo mensaje arranca una conversación nueva.
    cerrada: bool = False
    # Un agente humano escribió en la conversación: el bot calla en ella.
    silenciada: bool = False


class AlmacenDatosBotController(Protocol):
    """Datos del estado del bot como JSON por conversación (la base SQLite en producción)."""

    def leer(self, remota_id: str) -> dict[str, Any] | None: ...

    def guardar(self, remota_id: str, datos: dict[str, Any]) -> None: ...


class EstadosBotController(Protocol):
    """Estado del Agent Bot por conversación. En producción lo comparten todos los procesos."""

    def obtener(self, remota_id: str) -> EstadoBotController | None: ...

    def guardar(self, remota_id: str, estado: EstadoBotController) -> None: ...


class _AlmacenDatosMemoria:
    def __init__(self) -> None:
        self._datos: dict[str, dict[str, Any]] = {}

    def leer(self, remota_id: str) -> dict[str, Any] | None:
        return dict(self._datos[remota_id]) if remota_id in self._datos else None

    def guardar(self, remota_id: str, datos: dict[str, Any]) -> None:
        self._datos[remota_id] = dict(datos)


class EstadosBotSobreAlmacenController:
    """Estado del bot sobre un almacén compartido: se lee y se guarda como JSON."""

    def __init__(self, almacen: AlmacenDatosBotController) -> None:
        self._almacen = almacen

    def obtener(self, remota_id: str) -> EstadoBotController | None:
        datos = self._almacen.leer(remota_id)
        return None if datos is None else EstadoBotController(**datos)

    def guardar(self, remota_id: str, estado: EstadoBotController) -> None:
        datos = asdict(estado)
        self._almacen.guardar(remota_id, datos)


class EstadosBotMemoriaController(EstadosBotSobreAlmacenController):
    """Estado en memoria del proceso (tests y operación sin base)."""

    def __init__(self) -> None:
        super().__init__(_AlmacenDatosMemoria())


@dataclass(frozen=True)
class EstadoCompartidoBotController:
    """Estado y contadores del Agent Bot que comparten todos los procesos del servicio."""

    estados: EstadosBotController
    contadores: ContadoresController
