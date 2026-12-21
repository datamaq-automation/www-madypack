# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/habla.py
"""Puerto de entrada y procesamiento acústico DTW de señales del habla (#277)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Protocol

from src.domain.asistente.value_objects import SenalAudio as SenalAudio


class FuenteAudio(Protocol):
    """Puerto desacoplado para capturar o leer una señal del habla."""

    def leer_senal(self) -> SenalAudio:
        """Devuelve una señal discreta lista para análisis o reconocimiento."""
        ...


def generar_tono(
    frecuencia_hz: float,
    duracion_seg: float,
    *,
    frecuencia_muestreo: int = 16000,
    amplitud: float = 0.5,
) -> SenalAudio:
    """Sintetiza una señal senoidal pura para prácticas de laboratorio."""
    total = max(0, int(duracion_seg * frecuencia_muestreo))
    muestras = tuple(
        amplitud * math.sin(2.0 * math.pi * frecuencia_hz * i / frecuencia_muestreo)
        for i in range(total)
    )
    return SenalAudio(muestras=muestras, frecuencia_muestreo=frecuencia_muestreo)


def normalizar_amplitud(senal: SenalAudio) -> SenalAudio:
    """Escala la señal para que su pico absoluto sea 1.0 (o conserva ceros)."""
    if not senal.muestras:
        return senal
    pico = max(abs(x) for x in senal.muestras)
    if pico == 0.0:
        return senal
    return SenalAudio(
        muestras=tuple(x / pico for x in senal.muestras),
        frecuencia_muestreo=senal.frecuencia_muestreo,
    )


def pre_enfasis(senal: SenalAudio, coef: float = 0.97) -> SenalAudio:
    """Aplica filtro de pre-énfasis y[n] = x[n] - coef * x[n - 1]."""
    if not senal.muestras:
        return senal
    salida = [senal.muestras[0]]
    for i in range(1, len(senal.muestras)):
        salida.append(senal.muestras[i] - coef * senal.muestras[i - 1])
    return SenalAudio(muestras=tuple(salida), frecuencia_muestreo=senal.frecuencia_muestreo)


def energia_corto_plazo(trama: Sequence[float]) -> float:
    """Energía media por muestra en una trama."""
    if not trama:
        return 0.0
    return sum(x * x for x in trama) / len(trama)


def tasa_cruces_por_cero(trama: Sequence[float]) -> float:
    """Proporción de cambios de signo consecutivos (ZCR) en [0, 1]."""
    if len(trama) < 2:
        return 0.0
    cruces = sum(
        1
        for i in range(1, len(trama))
        if (trama[i] >= 0.0 > trama[i - 1]) or (trama[i] < 0.0 <= trama[i - 1])
    )
    return cruces / (len(trama) - 1)


def _ventana_hamming(n: int) -> tuple[float, ...]:
    if n <= 1:
        return (1.0,) * n
    return tuple(0.54 - 0.46 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n))


def enmarcar(
    senal: SenalAudio,
    *,
    tamano_trama: int = 256,
    salto: int = 128,
) -> tuple[tuple[float, ...], ...]:
    """Divide la señal en tramas con ventana de Hamming."""
    n = len(senal.muestras)
    if n < tamano_trama:
        return ()
    ventana = _ventana_hamming(tamano_trama)
    tramas: list[tuple[float, ...]] = []
    for inicio in range(0, n - tamano_trama + 1, salto):
        trama = tuple(senal.muestras[inicio + j] * ventana[j] for j in range(tamano_trama))
        tramas.append(trama)
    return tuple(tramas)


def recortar_silencios(
    senal: SenalAudio,
    *,
    umbral_energia: float = 0.01,
    tamano_trama: int = 128,
) -> SenalAudio:
    """VAD básico: recorta tramas iniciales y finales debajo del umbral de energía."""
    n = len(senal.muestras)
    activos = [
        i
        for i in range(0, n, tamano_trama)
        if energia_corto_plazo(senal.muestras[i : i + tamano_trama]) >= umbral_energia
    ]
    if not activos:
        return SenalAudio(muestras=(), frecuencia_muestreo=senal.frecuencia_muestreo)
    inicio = activos[0]
    fin = min(n, activos[-1] + tamano_trama)
    return SenalAudio(
        muestras=senal.muestras[inicio:fin],
        frecuencia_muestreo=senal.frecuencia_muestreo,
    )


def extraer_rasgos_acusticos(
    senal: SenalAudio,
    *,
    tamano_trama: int = 256,
    salto: int = 128,
) -> tuple[tuple[float, float], ...]:
    """Extrae secuencia de vectores `(energia, zcr)` por trama."""
    return tuple(
        (energia_corto_plazo(t), tasa_cruces_por_cero(t))
        for t in enmarcar(senal, tamano_trama=tamano_trama, salto=salto)
    )


def distancia_dtw(
    seq_a: Sequence[tuple[float, ...]],
    seq_b: Sequence[tuple[float, ...]],
) -> float:
    """Alineamiento temporal dinámico (DTW) con distancia euclídea entre vectores."""
    if not seq_a or not seq_b:
        return float("inf")
    n, m = len(seq_a), len(seq_b)
    dp = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            costo = math.sqrt(
                sum((a - b) ** 2 for a, b in zip(seq_a[i - 1], seq_b[j - 1], strict=True))
            )
            dp[i][j] = costo + min(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1])
    return dp[n][m] / (n + m)


def reconocer_palabra_dtw(
    entrada: SenalAudio,
    plantillas: Mapping[str, SenalAudio],
    *,
    tamano_trama: int = 256,
    salto: int = 128,
) -> tuple[str, float]:
    """Clasifica una señal aislada contra plantillas etiquetadas mediante DTW."""
    if not plantillas:
        raise ValueError("se requiere al menos una plantilla de audio")
    rasgos_in = extraer_rasgos_acusticos(entrada, tamano_trama=tamano_trama, salto=salto)
    distancias = {
        etiqueta: distancia_dtw(
            rasgos_in,
            extraer_rasgos_acusticos(ref, tamano_trama=tamano_trama, salto=salto),
        )
        for etiqueta, ref in plantillas.items()
    }
    mejor = min(distancias, key=lambda e: distancias[e])
    return mejor, distancias[mejor]
