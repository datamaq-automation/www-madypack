# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/dtos/recordatorio.py
"""Datos de entrada y salida del recordatorio de consultas (#556)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class PlazoRecordatorioRequest:
    desde: date
    dias_habiles: int
    feriados: frozenset[date]
    tope: int


@dataclass(frozen=True, slots=True)
class RecordatoriosResponse:
    pendientes: int
    enviados: int = 0
    fallidos: int = 0
