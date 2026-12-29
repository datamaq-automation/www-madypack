# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/avisos/ports.py
"""Puertos del aviso de fallas."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Protocol

from src.domain.avisos.value_objects import EstadoTarea, Marca


class EstadosGateway(Protocol):
    def leer_json(self, ruta: str) -> Mapping[str, Any] | None:
        """El objeto JSON, o None si falta, no se puede leer o no es un objeto."""
        ...

    def ultima_copia(self, patron: str) -> datetime | None:
        """Fecha de la copia cifrada más nueva, o None si no hay o no se puede leer."""
        ...


class TareasGateway(Protocol):
    def tarea(self, nombre: str) -> EstadoTarea | None:
        """Cómo está la tarea programada, o None si no se pudo saber."""
        ...


class SitiosGateway(Protocol):
    def responde(self, url: str) -> bool: ...


class MensajeroGateway(Protocol):
    def enviar(self, texto: str) -> None:
        """Lanza ErrorDeAviso si el mensaje no llegó."""
        ...


class LatidoGateway(Protocol):
    def latir(self) -> None:
        """Avisa al monitor externo que la corrida terminó. Lanza ErrorDeAviso si no pudo."""
        ...


class MarcasRepository(Protocol):
    def leer(self) -> dict[str, Marca]: ...

    def guardar(self, marcas: Mapping[str, Marca]) -> None: ...
