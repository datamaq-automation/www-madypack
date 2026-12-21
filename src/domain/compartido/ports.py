# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/compartido/ports.py
"""Puertos compartidos por todos los contextos: reloj del sistema y catálogo del negocio."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from src.domain.compartido.value_objects import Catalogo


class RelojGateway(Protocol):
    def ahora(self) -> datetime:
        """Momento actual con zona horaria UTC."""
        ...


class CatalogoGateway(Protocol):
    def cargar(self) -> Catalogo:
        """El catálogo vigente, ya validado. Un catálogo inválido es error: nunca uno parcial."""
        ...
