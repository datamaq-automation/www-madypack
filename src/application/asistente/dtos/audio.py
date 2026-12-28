# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/dtos/audio.py
"""DTOs para clasificación de audio WAV del asistente."""

from __future__ import annotations

from pydantic import BaseModel
from src.domain.asistente.value_objects import SenalAudio


class ClasificarAudioRequest(BaseModel):
    senal: SenalAudio


class ClasificarAudioResponse(BaseModel):
    etiqueta: str
    confianza: float
