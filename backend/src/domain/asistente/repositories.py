# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de persistencia de las conversaciones del asistente (SPEC 20)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from domain.asistente.entities import Conversacion


class RepositorioConversaciones(Protocol):
    def guardar(self, id: str, conversacion: Conversacion, momento: datetime) -> None:
        """Crea o reemplaza la conversación. Solo estado y datos del catálogo: sin texto libre."""
        ...

    def obtener(self, id: str) -> Conversacion | None: ...

    def registrar_no_entendido(self, texto: str, momento: datetime) -> None:
        """Guarda un mensaje no entendido, ya enmascarado, sin id de conversación ni IP."""
        ...
