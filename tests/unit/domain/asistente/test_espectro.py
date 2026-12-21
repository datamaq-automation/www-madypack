# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_espectro.py
"""Pruebas de análisis espectral (FFT/DFT, espectrograma y MFCC) (#300)."""

from __future__ import annotations

import math

from src.domain.asistente.services.espectro import (
    banco_filtros_mel,
    espectrograma_magnitud,
    extraer_mfcc,
    fft_radix2,
    frecuencia_dominante,
    magnitud_espectro,
)
from src.domain.asistente.services.habla import generar_tono


def test_fft_radix2_y_dft_detectan_frecuencia_de_tono_puro() -> None:
    tono = generar_tono(1000.0, 0.032, frecuencia_muestreo=16000)
    muestras_pot2 = tono.muestras[:256]
    freq_fft = frecuencia_dominante(muestras_pot2, 16000)
    assert abs(freq_fft - 1000.0) <= 16000 / 256

    muestras_no_pot2 = tono.muestras[:200]
    freq_dft = frecuencia_dominante(muestras_no_pot2, 16000)
    assert abs(freq_dft - 1000.0) <= 16000 / 200


def test_fft_casos_borde_y_parseval() -> None:
    assert fft_radix2(()) == ()
    assert fft_radix2((3.0,)) == (3.0 + 0j,)
    assert magnitud_espectro(()) == ()
    assert frecuencia_dominante((1.0,), 16000) == 0.0

    x = (1.0, -0.5, 0.25, 0.75)
    espectro = fft_radix2(x)
    energia_tiempo = sum(v * v for v in x)
    energia_freq = sum(abs(c) ** 2 for c in espectro) / len(x)
    assert math.isclose(energia_tiempo, energia_freq, rel_tol=1e-9)


def test_espectrograma_y_mfcc_dimensiones_y_discriminacion() -> None:
    grave = generar_tono(250.0, 0.05, frecuencia_muestreo=16000)
    agudo = generar_tono(2500.0, 0.05, frecuencia_muestreo=16000)

    esp = espectrograma_magnitud(grave, tamano_trama=256, salto=128)
    assert len(esp) > 0
    assert len(esp[0]) == 129

    filtros = banco_filtros_mel(20, 256, 16000)
    assert len(filtros) == 20
    assert len(filtros[0]) == 129

    mfcc_grave = extraer_mfcc(grave, tamano_trama=256, salto=128, n_filtros=20, n_coef=13)
    mfcc_agudo = extraer_mfcc(agudo, tamano_trama=256, salto=128, n_filtros=20, n_coef=13)
    assert len(mfcc_grave) > 0
    assert len(mfcc_grave[0]) == 13
    assert mfcc_grave[0] != mfcc_agudo[0]
