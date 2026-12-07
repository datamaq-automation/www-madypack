# SPDX-License-Identifier: AGPL-3.0-or-later
"""Etapas y rutas del proceso productivo (docs/proceso-productivo.md). Dominio puro.

- Etapa: un paso del proceso, propio o externo, con su elemento del costo y su depósito de salida.
- Ruta: una secuencia de etapas con sus indicadores (manijas, impresión, delivery).
- El costo de una ruta es la suma del costo de sus etapas. Si falta el de cualquiera, la ruta
  queda pendiente (None). Nunca se suma un cero en su lugar.

Los costos por etapa son datos con vigencia (no código): llegan como mapa nombre → costo por bolsa.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class TipoEtapa(Enum):
    PROPIA = "propia"
    EXTERNA = "externa"


@dataclass(frozen=True, slots=True)
class Etapa:
    nombre: str
    tipo: TipoEtapa
    elemento: str  # elemento del costo que absorbe, p. ej. "tercerizacion" o "cuerdas_y_manijas"
    deposito_salida: str | None = None  # p. ej. "bolsas_lisas"; None si no es un depósito de salida

    def __post_init__(self) -> None:
        if not self.nombre.strip():
            raise ValueError("la etapa necesita un nombre")


@dataclass(frozen=True, slots=True)
class Ruta:
    nombre: str
    etapas: tuple[Etapa, ...]
    manijas: bool
    impresion: bool
    delivery: bool

    def __post_init__(self) -> None:
        if not self.etapas:
            raise ValueError("una ruta necesita al menos una etapa")
        nombres = [e.nombre for e in self.etapas]
        if len(set(nombres)) != len(nombres):
            raise ValueError(f"la ruta {self.nombre} repite una etapa")


def costo_de_ruta(ruta: Ruta, costos_por_etapa: Mapping[str, Decimal | None]) -> Decimal | None:
    """Suma el costo por bolsa de las etapas. Si falta alguno, devuelve None (pendiente)."""
    total = Decimal(0)
    for etapa in ruta.etapas:
        costo = costos_por_etapa.get(etapa.nombre)
        if costo is None:
            return None
        total += costo
    return total
