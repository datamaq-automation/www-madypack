# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/sintesis.py
"""Síntesis básica del habla por formantes (modelo fuente-filtro) en Python puro (#315)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Final

from src.domain.asistente.services.habla import normalizar_amplitud
from src.domain.asistente.value_objects import SenalAudio

FORMANTES_VOCALES: Final[dict[str, tuple[tuple[float, float], ...]]] = {
    "a": ((730.0, 80.0), (1090.0, 90.0), (2440.0, 120.0)),
    "e": ((530.0, 70.0), (1840.0, 90.0), (2480.0, 120.0)),
    "i": ((270.0, 60.0), (2290.0, 90.0), (3010.0, 120.0)),
    "o": ((570.0, 75.0), (840.0, 85.0), (2410.0, 120.0)),
    "u": ((300.0, 65.0), (870.0, 85.0), (2240.0, 120.0)),
}
_PESOS_FORMANTES: Final = (1.0, 0.8, 0.5)


def fuente_glotico(
    f0_hz: float,
    duracion_seg: float,
    *,
    frecuencia_muestreo: int = 16000,
) -> tuple[float, ...]:
    """Genera un tren periódico de pulsos glóticos a frecuencia fundamental ``f0_hz``."""
    if f0_hz <= 0 or duracion_seg <= 0 or frecuencia_muestreo <= 0:
        raise ValueError("f0_hz, duracion_seg y frecuencia_muestreo deben ser positivos")
    total = round(duracion_seg * frecuencia_muestreo)
    periodo = max(1, round(frecuencia_muestreo / f0_hz))
    return tuple(1.0 if i % periodo == 0 else 0.0 for i in range(total))


def aplicar_resonador(
    muestras: Sequence[float],
    frecuencia_hz: float,
    ancho_banda_hz: float,
    frecuencia_muestreo: int,
) -> tuple[float, ...]:
    """Filtro resonante IIR de 2.º orden para modelar un formante."""
    if not muestras:
        return ()
    r = math.exp(-math.pi * ancho_banda_hz / frecuencia_muestreo)
    c = -(r * r)
    b = 2.0 * r * math.cos(2.0 * math.pi * frecuencia_hz / frecuencia_muestreo)
    a = 1.0 - b - c
    salida: list[float] = []
    y1, y2 = 0.0, 0.0
    for x in muestras:
        y = a * x + b * y1 + c * y2
        salida.append(y)
        y2, y1 = y1, y
    return tuple(salida)


def sintetizar_vocal(
    vocal: str,
    duracion_seg: float = 0.2,
    *,
    f0_hz: float = 120.0,
    frecuencia_muestreo: int = 16000,
) -> SenalAudio:
    """Sintetiza una vocal del español mediante banco paralelo de formantes."""
    clave = vocal.strip().lower()
    if clave not in FORMANTES_VOCALES:
        raise ValueError(f"vocal desconocida: {vocal!r}")
    fuente = fuente_glotico(f0_hz, duracion_seg, frecuencia_muestreo=frecuencia_muestreo)
    bandas = [
        aplicar_resonador(fuente, freq, ancho, frecuencia_muestreo)
        for freq, ancho in FORMANTES_VOCALES[clave]
    ]
    mezcla = tuple(
        sum(peso * banda[i] for peso, banda in zip(_PESOS_FORMANTES, bandas, strict=True))
        for i in range(len(fuente))
    )
    return normalizar_amplitud(SenalAudio(mezcla, frecuencia_muestreo=frecuencia_muestreo))
