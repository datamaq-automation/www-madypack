# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/reloj.py
from __future__ import annotations

from datetime import UTC, datetime


class RelojSistema:
    def ahora(self) -> datetime:
        return datetime.now(UTC)
