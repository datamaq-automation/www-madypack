# SPDX-License-Identifier: AGPL-3.0-or-later
"""Referencias de mercado: banda de precios de competidores directos. Solo referencia.

Reglas:
- Una observación se normaliza por medida, papel y tramo; si le falta un campo, se descarta.
- Los atípicos se descartan con la mediana: fuera de ±50 % de ella, no entran.
- La banda sale de los cuartiles (piso = p25, techo = p75) de la muestra limpia.
- Con menos de `minimo_muestra` observaciones no hay banda: «sin dato», nunca un valor inventado.
- La banda lleva fuente y fecha. La lista de competidores la fija el dueño (pendiente).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Protocol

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
