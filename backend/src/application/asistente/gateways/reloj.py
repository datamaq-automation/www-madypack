# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de reloj del asistente. La implementación se arma en la composición."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol


class Reloj(Protocol):
    def ahora(self) -> datetime: ...
