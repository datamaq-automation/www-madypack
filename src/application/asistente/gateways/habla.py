# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de entrada de señales acústicas para prácticas de laboratorio (#277)."""

from __future__ import annotations

from typing import Protocol

from domain.asistente.habla import SenalAudio


class FuenteAudio(Protocol):
    """Puerto desacoplado para capturar o leer una señal del habla."""

    def leer_senal(self) -> SenalAudio:
        """Devuelve una señal discreta lista para análisis o reconocimiento."""
        ...
