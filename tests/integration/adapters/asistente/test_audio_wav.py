# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/asistente/test_audio_wav.py
"""Pruebas del adaptador WAV para el puerto FuenteAudio (#299)."""

from __future__ import annotations

import struct
import wave
from pathlib import Path

import pytest
from src.adapters.asistente.gateways.audio_wav import AudioWavGateway, guardar_wav
from src.domain.asistente.services.habla import FuenteAudio, SenalAudio, generar_tono


def test_ida_y_vuelta_wav_mono_pcm16(tmp_path: Path) -> None:
    tono = generar_tono(440.0, 0.05, frecuencia_muestreo=16000, amplitud=0.5)
    ruta = tmp_path / "tono.wav"
    guardar_wav(ruta, tono)

    fuente: FuenteAudio = AudioWavGateway(ruta)
    leida = fuente.leer_senal()

    assert leida.frecuencia_muestreo == 16000
    assert len(leida.muestras) == len(tono.muestras)
    assert all(abs(a - b) < 1e-3 for a, b in zip(leida.muestras, tono.muestras, strict=True))


def test_wav_estereo_promedia_canales(tmp_path: Path) -> None:
    ruta = tmp_path / "estereo.wav"
    with wave.open(str(ruta), "wb") as archivo:
        archivo.setnchannels(2)
        archivo.setsampwidth(2)
        archivo.setframerate(8000)
        archivo.writeframes(struct.pack("<4h", 16384, -16384, 32767, 32767))

    leida = AudioWavGateway(ruta).leer_senal()
    assert leida.frecuencia_muestreo == 8000
    assert len(leida.muestras) == 2
    assert abs(leida.muestras[0]) < 1e-6
    assert leida.muestras[1] > 0.99


def test_wav_ancho_no_soportado_falla(tmp_path: Path) -> None:
    ruta = tmp_path / "8bit.wav"
    with wave.open(str(ruta), "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(1)
        archivo.setframerate(8000)
        archivo.writeframes(b"\x80\x80")

    with pytest.raises(ValueError, match="formato WAV no soportado"):
        AudioWavGateway(ruta).leer_senal()


def test_guardar_wav_acota_amplitud_fuera_de_rango(tmp_path: Path) -> None:
    ruta = tmp_path / "sub" / "clipeado.wav"
    guardar_wav(ruta, SenalAudio((2.0, -2.0), frecuencia_muestreo=8000))
    leida = AudioWavGateway(ruta).leer_senal()
    assert leida.muestras[0] > 0.99
    assert leida.muestras[1] < -0.99
