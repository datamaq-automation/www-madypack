# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos compartidos por todos los contextos (catalogo): reloj del sistema."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol


class RelojGateway(Protocol):
    def ahora(self) -> datetime:
        """Momento actual con zona horaria UTC."""
        ...
