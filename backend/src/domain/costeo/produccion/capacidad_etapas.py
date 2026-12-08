# SPDX-License-Identifier: AGPL-3.0-or-later
"""Capacidad de una ruta por etapa: el cuello de botella (dominio puro).

Cada etapa tiene su capacidad normal, calculada con PoliticaDeCapacidadNormal.
La capacidad de la ruta es la de su etapa más lenta: el cuello de botella. Si falta la capacidad de
cualquier etapa, la ruta no tiene capacidad (pendiente): nunca se asume la de otra etapa.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from domain.costeo.capacidad.capacidad_normal import CapacidadNormal
from domain.costeo.produccion.rutas import Ruta


@dataclass(frozen=True, slots=True)
class CapacidadDeRuta:
    bolsas_por_mes: Decimal
    cuello_de_botella: str  # nombre de la etapa que limita el ritmo
    versiones: tuple[str, ...]  # versiones de la capacidad de cada etapa, para trazabilidad


def capacidad_de_ruta(
    ruta: Ruta, capacidades: Mapping[str, CapacidadNormal | None]
) -> CapacidadDeRuta | None:
    """Capacidad de la ruta = la menor de sus etapas. None si falta alguna."""
    mas_lenta: tuple[str, CapacidadNormal] | None = None
    versiones: list[str] = []
    for etapa in ruta.etapas:
        cap = capacidades.get(etapa.nombre)
        if cap is None:
            return None
        versiones.append(cap.version)
        if mas_lenta is None or cap.bolsas_por_mes < mas_lenta[1].bolsas_por_mes:
            mas_lenta = (etapa.nombre, cap)
    assert mas_lenta is not None  # una ruta tiene al menos una etapa
    return CapacidadDeRuta(
        bolsas_por_mes=mas_lenta[1].bolsas_por_mes,
        cuello_de_botella=mas_lenta[0],
        versiones=tuple(versiones),
    )
