# SPDX-License-Identifier: AGPL-3.0-or-later
"""Políticas de capacidad normal (estrategias intercambiables).

Vigente: promedio móvil de 12 meses (decisión del dueño, 29/11/2026). Los otros criterios (24 meses,
capacidad práctica, capacidad ideal) se agregan como nuevas clases, sin tocar los sistemas de costo.
La política devuelve None si falta historia: nunca inventa un valor.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from domain.costeo.capacidad.capacidad_normal import CapacidadNormal
from domain.costeo.capacidad.produccion_historica import ProduccionMensual


class PoliticaDeCapacidadNormal(Protocol):
    nombre: str

    def capacidad(
        self, historia: Sequence[ProduccionMensual], hoy: date
    ) -> CapacidadNormal | None: ...


def _mes_anterior(anio: int, mes: int) -> tuple[int, int]:
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


def _ultimos_meses(hoy: date, cantidad: int) -> list[str]:
    """Los `cantidad` meses completos anteriores al mes de `hoy`, del más viejo al más nuevo."""
    anio, mes = hoy.year, hoy.month
    meses: list[str] = []
    for _ in range(cantidad):
        anio, mes = _mes_anterior(anio, mes)
        meses.append(f"{anio:04d}-{mes:02d}")
    return list(reversed(meses))


def version_capacidad(nombre: str, historia_usada: Sequence[ProduccionMensual]) -> str:
    """Huella de la política y de los meses usados. Solo el hash: sin números sueltos."""
    detalle = ";".join(f"{m.mes}:{m.bolsas}" for m in sorted(historia_usada, key=lambda m: m.mes))
    huella = hashlib.sha256(f"{nombre}|{detalle}".encode()).hexdigest()[:16]
    return f"capacidad;politica={nombre};historia={huella}"


class PromedioMovil:
    """Promedio de los últimos `meses` meses completos. Si falta un mes, no hay capacidad."""

    def __init__(self, meses: int) -> None:
        if meses <= 0:
            raise ValueError("el promedio móvil necesita al menos un mes")
        self._meses = meses
        self.nombre = f"promedio-movil-{meses}"

    def capacidad(self, historia: Sequence[ProduccionMensual], hoy: date) -> CapacidadNormal | None:
        por_mes = {m.mes: m for m in historia}
        esperados = _ultimos_meses(hoy, self._meses)
        if any(mes not in por_mes for mes in esperados):
            return None
        usados = [por_mes[mes] for mes in esperados]
        promedio = sum((m.bolsas for m in usados), Decimal(0)) / Decimal(self._meses)
        if promedio <= 0:
            return None
        return CapacidadNormal(
            bolsas_por_mes=promedio,
            criterio=self.nombre,
            version=version_capacidad(self.nombre, usados),
        )


VIGENTE: PoliticaDeCapacidadNormal = PromedioMovil(meses=12)
