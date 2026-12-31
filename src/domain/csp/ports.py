# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/csp/ports.py
"""Dónde se cuentan los informes de la CSP."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Protocol


class ConteosCspRepository(Protocol):
    def sumar(self, dia: date, violaciones: Sequence[tuple[str, str]]) -> None: ...
