# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/audio_wav.py
"""Adaptador WAV (stdlib ``wave``) para el puerto ``FuenteAudio`` (#299)."""

from __future__ import annotations

import struct
import wave
from pathlib import Path

from src.domain.asistente.value_objects import SenalAudio

_ESCALA_PCM16 = 32768.0
_MAX_PCM16 = 32767


def _a_pcm16(valor: float) -> int:
    acotado = max(-1.0, min(1.0, valor))
    return round(acotado * _MAX_PCM16)


def _decodificar_pcm16(crudo: bytes, canales: int) -> tuple[float, ...]:
    total_enteros = len(crudo) // 2
    enteros = struct.unpack(f"<{total_enteros}h", crudo)
    if canales == 1:
        return tuple(v / _ESCALA_PCM16 for v in enteros)
    return tuple(
        sum(enteros[i : i + canales]) / (canales * _ESCALA_PCM16)
        for i in range(0, total_enteros, canales)
    )


class AudioWavGateway:
    """Lee un archivo WAV PCM de 16 bits como ``SenalAudio``."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def leer_senal(self) -> SenalAudio:
        with wave.open(str(self._ruta), "rb") as archivo:
            canales = archivo.getnchannels()
            ancho = archivo.getsampwidth()
            frecuencia = archivo.getframerate()
            cuadros = archivo.getnframes()
            if ancho != 2 or canales < 1:
                raise ValueError(f"formato WAV no soportado: ancho={ancho}, canales={canales}")
            crudo = archivo.readframes(cuadros)
        return SenalAudio(
            muestras=_decodificar_pcm16(crudo, canales),
            frecuencia_muestreo=frecuencia,
        )


def guardar_wav(ruta: Path, senal: SenalAudio) -> None:
    """Guarda una ``SenalAudio`` en formato WAV PCM de 16 bits mono."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    enteros = [_a_pcm16(m) for m in senal.muestras]
    crudo = struct.pack(f"<{len(enteros)}h", *enteros)
    with wave.open(str(ruta), "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(senal.frecuencia_muestreo)
        archivo.writeframes(crudo)
