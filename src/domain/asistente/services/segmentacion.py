# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/segmentacion.py
"""Algoritmos de segmentación de oraciones/cláusulas y palabras (#270)."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Final

from src.domain.asistente.value_objects import sin_tildes

_FIN_ORACION: Final = re.compile(r"[.!?;।\n]+")
_CONECTORES: Final = re.compile(r"\b(?:pero|ademas|tambien)\b", re.IGNORECASE)

FRECUENCIAS_DOMINIO: Final[dict[str, int]] = {
    "bolsa": 100,
    "bolsas": 120,
    "kraft": 90,
    "papel": 80,
    "madera": 60,
    "marron": 60,
    "blanco": 70,
    "blancas": 70,
    "manija": 85,
    "manijas": 65,
    "logo": 85,
    "impresion": 60,
    "colores": 55,
    "color": 50,
    "con": 110,
    "sin": 105,
    "para": 75,
    "de": 120,
    "y": 115,
    "quiero": 95,
    "necesito": 90,
    "cotizar": 85,
    "hola": 80,
    "envio": 50,
    "plazo": 50,
    "minimo": 50,
    "unidades": 45,
}


def segmentar_oraciones(texto: str) -> tuple[str, ...]:
    """Divide un mensaje compuesto en oraciones y cláusulas limpias."""
    if not texto.strip():
        return ()
    bloques = _FIN_ORACION.split(texto)
    salida: list[str] = []
    for bloque in bloques:
        for parte in _CONECTORES.split(bloque):
            limpia = " ".join(parte.split())
            if limpia:
                salida.append(limpia)
    return tuple(salida)


def _costo_token(sub: str, freqs: Mapping[str, int], total: float) -> float:
    if sub.isdigit():
        return 1.5
    if sub in freqs:
        return -math.log(freqs[sub] / total)
    return 12.0 + 2.5 * len(sub)


def segmentar_palabras(
    cadena: str,
    frecuencias: Mapping[str, int] | None = None,
) -> tuple[str, ...]:
    """Segmenta una cadena sin espacios mediante programación dinámica (costo mínimo)."""
    limpia = sin_tildes(cadena.lower().strip())
    if not limpia:
        return ()
    freqs = frecuencias or FRECUENCIAS_DOMINIO
    total = float(sum(freqs.values()) + 10)
    n = len(limpia)
    mejor_costo = [0.0] + [float("inf")] * n
    anterior = [0] * (n + 1)

    for fin in range(1, n + 1):
        for ini in range(max(0, fin - 20), fin):
            sub = limpia[ini:fin]
            costo = mejor_costo[ini] + _costo_token(sub, freqs, total)
            if costo < mejor_costo[fin]:
                mejor_costo[fin] = costo
                anterior[fin] = ini

    partes: list[str] = []
    pos = n
    while pos > 0:
        ini = anterior[pos]
        partes.append(limpia[ini:pos])
        pos = ini
    partes.reverse()
    return tuple(partes)
