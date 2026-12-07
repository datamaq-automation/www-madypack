# SPDX-License-Identifier: AGPL-3.0-or-later
"""Vigencia de un presupuesto: fecha de emisión y de vencimiento."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Vigencia:
    emitido: date
    vence: date

    def __post_init__(self) -> None:
        if self.vence < self.emitido:
            raise ValueError("el vencimiento no puede ser anterior a la emisión")

    def vigente_en(self, dia: date) -> bool:
        return self.emitido <= dia <= self.vence
