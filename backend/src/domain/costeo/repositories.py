# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos del costeo: fuentes de datos y parámetros que implementa la infraestructura."""

from __future__ import annotations

from typing import Protocol

from domain.costeo.value_objects import (
    ProduccionMensual,
)


class ProduccionHistorica(Protocol):
    def meses(self) -> list[ProduccionMensual]:
        """Historia completa disponible. Lista vacía si no hay datos cargados."""
        ...
