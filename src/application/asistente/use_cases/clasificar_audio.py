# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/use_cases/clasificar_audio.py
"""Caso de uso para preprocesar y clasificar una señal de audio del asistente."""

from __future__ import annotations

from src.application.asistente.dtos.audio import (
    ClasificarAudioRequest,
    ClasificarAudioResponse,
)
from src.domain.asistente.services.espectro import extraer_mfcc
from src.domain.asistente.services.habla import normalizar_amplitud, recortar_silencios
from src.domain.asistente.services.hmm import ClasificadorHMM
from src.domain.asistente.value_objects import SenalAudio


def _preprocesar_senal(senal: SenalAudio) -> SenalAudio:
    normalizada = normalizar_amplitud(senal)
    recortada = recortar_silencios(normalizada)
    return recortada if recortada.muestras else normalizada


class ClasificarAudioUseCase:
    """Extrae MFCC tras preprocesar la señal y clasifica con HMM."""

    def __init__(self, modelo: ClasificadorHMM) -> None:
        self._modelo = modelo

    def execute(self, request: ClasificarAudioRequest) -> ClasificarAudioResponse | None:
        mfcc = extraer_mfcc(_preprocesar_senal(request.senal), tamano_trama=256, salto=128)
        if not mfcc:
            return None
        pred = self._modelo.predecir_con_confianza(mfcc)
        return ClasificarAudioResponse(etiqueta=pred.etiqueta, confianza=pred.confianza)
