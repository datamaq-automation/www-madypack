# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/espectro.py
"""Análisis espectral en Python puro: FFT/DFT, espectrograma y MFCC (#300)."""

from __future__ import annotations

import cmath
import math
from collections.abc import Sequence

from src.domain.asistente.services.habla import enmarcar
from src.domain.asistente.value_objects import SenalAudio

_EPSILON = 1e-12


def _dft(muestras: Sequence[float | complex]) -> tuple[complex, ...]:
    n = len(muestras)
    factor = -2j * math.pi / n
    return tuple(sum(muestras[t] * cmath.exp(factor * k * t) for t in range(n)) for k in range(n))


def fft_radix2(muestras: Sequence[float | complex]) -> tuple[complex, ...]:
    """Transformada rápida de Fourier (Cooley-Tukey radix-2; DFT si N no es potencia de 2)."""
    n = len(muestras)
    if n == 0:
        return ()
    if n == 1:
        return (complex(muestras[0]),)
    if n & (n - 1) != 0:
        return _dft(muestras)
    pares = fft_radix2(muestras[0::2])
    impares = fft_radix2(muestras[1::2])
    mitad = n // 2
    giros = [cmath.exp(-2j * math.pi * k / n) * impares[k] for k in range(mitad)]
    izquierda = [pares[k] + giros[k] for k in range(mitad)]
    derecha = [pares[k] - giros[k] for k in range(mitad)]
    return tuple(izquierda + derecha)


def magnitud_espectro(muestras: Sequence[float]) -> tuple[float, ...]:
    """Magnitudes del espectro unilateral (bins ``0 .. N // 2``)."""
    if not muestras:
        return ()
    espectro = fft_radix2(muestras)
    limite = len(muestras) // 2 + 1
    return tuple(abs(espectro[k]) for k in range(limite))


def frecuencia_dominante(muestras: Sequence[float], frecuencia_muestreo: int) -> float:
    """Estima la frecuencia con mayor energía espectral (Hz)."""
    magnitudes = magnitud_espectro(muestras)
    if len(magnitudes) <= 1:
        return 0.0
    indice = max(range(1, len(magnitudes)), key=lambda k: magnitudes[k])
    return indice * frecuencia_muestreo / len(muestras)


def espectrograma_magnitud(
    senal: SenalAudio,
    *,
    tamano_trama: int = 256,
    salto: int = 128,
) -> tuple[tuple[float, ...], ...]:
    """Espectrograma de magnitud por tramas con ventana de Hamming."""
    tramas = enmarcar(senal, tamano_trama=tamano_trama, salto=salto)
    return tuple(magnitud_espectro(trama) for trama in tramas)


def _hz_a_mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _mel_a_hz(mel: float) -> float:
    return float(700.0 * (10.0 ** (mel / 2595.0) - 1.0))


def _peso_triangular(k: int, izq: int, centro: int, der: int) -> float:
    if izq < k < centro and centro > izq:
        return (k - izq) / (centro - izq)
    if centro <= k < der and der > centro:
        return (der - k) / (der - centro)
    return 0.0


def banco_filtros_mel(
    n_filtros: int,
    tamano_fft: int,
    frecuencia_muestreo: int,
    *,
    f_min: float = 0.0,
    f_max: float | None = None,
) -> tuple[tuple[float, ...], ...]:
    """Construye ``n_filtros`` filtros triangulares en escala Mel."""
    tope = f_max if f_max is not None else frecuencia_muestreo / 2.0
    mel_min, mel_max = _hz_a_mel(f_min), _hz_a_mel(tope)
    paso_mel = (mel_max - mel_min) / (n_filtros + 1)
    puntos_hz = [_mel_a_hz(mel_min + i * paso_mel) for i in range(n_filtros + 2)]
    bins = [math.floor((tamano_fft + 1) * hz / frecuencia_muestreo) for hz in puntos_hz]
    n_bins = tamano_fft // 2 + 1
    return tuple(
        tuple(_peso_triangular(k, bins[m - 1], bins[m], bins[m + 1]) for k in range(n_bins))
        for m in range(1, n_filtros + 1)
    )


def _dct_tipo_2(valores: Sequence[float], n_coef: int) -> tuple[float, ...]:
    total = len(valores)
    escala = math.pi / total
    return tuple(
        sum(valores[m] * math.cos(escala * (m + 0.5) * k) for m in range(total))
        for k in range(n_coef)
    )


def mfcc_trama(
    trama: Sequence[float],
    frecuencia_muestreo: int,
    *,
    n_filtros: int = 20,
    n_coef: int = 13,
) -> tuple[float, ...]:
    """Calcula ``n_coef`` coeficientes MFCC de una trama en el dominio del tiempo."""
    if not trama:
        return ()
    potencia = [mag * mag / len(trama) for mag in magnitud_espectro(trama)]
    filtros = banco_filtros_mel(n_filtros, len(trama), frecuencia_muestreo)
    energias_log = [
        math.log(max(_EPSILON, sum(p * w for p, w in zip(potencia, filtro, strict=True))))
        for filtro in filtros
    ]
    return _dct_tipo_2(energias_log, n_coef)


def extraer_mfcc(
    senal: SenalAudio,
    *,
    tamano_trama: int = 256,
    salto: int = 128,
    n_filtros: int = 20,
    n_coef: int = 13,
) -> tuple[tuple[float, ...], ...]:
    """Extrae la secuencia de vectores MFCC de una señal enmarcada."""
    tramas = enmarcar(senal, tamano_trama=tamano_trama, salto=salto)
    return tuple(
        mfcc_trama(trama, senal.frecuencia_muestreo, n_filtros=n_filtros, n_coef=n_coef)
        for trama in tramas
    )
