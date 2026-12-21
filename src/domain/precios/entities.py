# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/entities.py
"""Entidades e indicadores de precios: márgenes (contribución/ganancia) y referencias de mercado."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Protocol


class BaseDelMargen(Enum):
    """Base sobre la que se aplica el margen fijo. El dueño fijó el costo completo (por defecto)."""

    COSTO_COMPLETO = "costo_completo"
    COSTO_VARIABLE = "costo_variable"
    PRECIO = "precio"


@dataclass(frozen=True, slots=True)
class MargenDeContribucion:
    precio: Decimal
    costo_variable: Decimal

    @property
    def monto(self) -> Decimal:
        return self.precio - self.costo_variable

    def porcentaje_sobre_precio(self) -> Decimal:
        return self.monto / self.precio

    def porcentaje_sobre_costo(self) -> Decimal:
        return self.monto / self.costo_variable


@dataclass(frozen=True, slots=True)
class MargenDeGanancia:
    precio: Decimal
    costo_completo: Decimal

    @property
    def monto(self) -> Decimal:
        return self.precio - self.costo_completo

    def porcentaje_sobre_precio(self) -> Decimal:
        return self.monto / self.precio

    def porcentaje_sobre_costo(self) -> Decimal:
        return self.monto / self.costo_completo


def margen_de_contribucion(
    precio: Decimal | None, costo_variable: Decimal | None
) -> MargenDeContribucion | None:
    if precio is None or costo_variable is None or precio <= 0 or costo_variable <= 0:
        return None
    return MargenDeContribucion(precio, costo_variable)


def margen_de_ganancia(
    precio: Decimal | None, costo_completo: Decimal | None
) -> MargenDeGanancia | None:
    if precio is None or costo_completo is None or precio <= 0 or costo_completo <= 0:
        return None
    return MargenDeGanancia(precio, costo_completo)


MINIMO_MUESTRA = 5
UMBRAL_ATIPICO = Decimal("0.5")


@dataclass(frozen=True, slots=True)
class Clave:
    """Lo que hace comparable una bolsa: medida, papel y tramo de cantidad."""

    medida: str
    papel: str
    tramo: int  # cantidad de referencia, p. ej. 1000


@dataclass(frozen=True, slots=True)
class Observacion:
    clave: Clave
    precio: Decimal
    fuente: str
    fecha: date


@dataclass(frozen=True, slots=True)
class BandaDeReferencia:
    clave: Clave
    piso: Decimal
    techo: Decimal
    muestra: int
    fuente: str
    fecha: date


class ReferenciaDeMercado(Protocol):
    def banda(self, clave: Clave, fecha: date) -> BandaDeReferencia | None:
        """La banda vigente para la clave en la fecha, o None si no hay muestra suficiente."""
        ...


def _cuartil(valores: list[Decimal], q: Decimal) -> Decimal:
    """Cuartil por interpolación lineal (q entre 0 y 1). La lista debe estar ordenada y no vacía."""
    if len(valores) == 1:
        return valores[0]
    posicion = (len(valores) - 1) * q
    bajo = int(posicion)
    resto = posicion - bajo
    if bajo + 1 >= len(valores):
        return valores[-1]
    return valores[bajo] + (valores[bajo + 1] - valores[bajo]) * resto


def calcular_banda(
    observaciones: list[Observacion],
    clave: Clave,
    fecha: date,
    minimo_muestra: int = MINIMO_MUESTRA,
) -> BandaDeReferencia | None:
    """Banda de una clave a partir de sus observaciones. None si la muestra limpia es chica."""
    precios = sorted(o.precio for o in observaciones if o.clave == clave and o.precio > 0)
    if not precios:
        return None
    mediana = Decimal(str(median(precios)))
    limpios = sorted(p for p in precios if abs(p - mediana) <= mediana * UMBRAL_ATIPICO)
    if len(limpios) < minimo_muestra:
        return None
    fuentes = sorted({o.fuente for o in observaciones if o.clave == clave})
    return BandaDeReferencia(
        clave=clave,
        piso=_cuartil(limpios, Decimal("0.25")),
        techo=_cuartil(limpios, Decimal("0.75")),
        muestra=len(limpios),
        fuente=", ".join(fuentes),
        fecha=fecha,
    )
