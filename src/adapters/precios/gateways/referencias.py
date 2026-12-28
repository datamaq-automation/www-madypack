# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/referencias.py
"""Adaptadores de ReferenciaDeMercado: manual (respaldo) y automático (fuentes inyectadas).

- ReferenciaManualGateway: bandas cargadas a mano por el dueño. Es el respaldo.
- ReferenciaAutomaticaGateway: lee observaciones de fuentes inyectadas (funciones que devuelven
  filas).
  Por defecto no hay fuente: no se llama a nadie. Cada fila se normaliza; las que no sirven se
  descartan. Una fuente que falla se omite y se registra solo el tipo de error.

Ningún precio ajeno se copia: la banda es solo referencia.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from src.domain.precios.entities import (
    MINIMO_MUESTRA,
    BandaDeReferencia,
    Clave,
    Observacion,
    calcular_banda,
)

log = logging.getLogger(__name__)

Fuente = Callable[[], Iterable[Mapping[str, Any]]]


class ReferenciaManualGateway:
    def __init__(self, bandas: Mapping[Clave, BandaDeReferencia]) -> None:
        self._bandas = dict(bandas)

    def banda(self, clave: Clave, fecha: date) -> BandaDeReferencia | None:
        del fecha  # la banda manual lleva su propia fecha
        return self._bandas.get(clave)


def normalizar_fila(fila: Mapping[str, Any], fuente: str, fecha: date) -> Observacion | None:
    """Fila de competidor → observación. None si falta un campo o el precio no es positivo."""
    try:
        clave = Clave(
            medida=str(fila["medida"]),
            papel=str(fila["papel"]),
            tramo=int(fila["cantidad"]),
        )
        precio = Decimal(str(fila["precio"]))
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return None
    if precio <= 0:
        return None
    return Observacion(clave=clave, precio=precio, fuente=fuente, fecha=fecha)


class ReferenciaAutomaticaGateway:
    def __init__(
        self, fuentes: Sequence[tuple[str, Fuente]] = (), minimo_muestra: int = MINIMO_MUESTRA
    ):
        self._fuentes = tuple(fuentes)
        self._minimo = minimo_muestra

    def observaciones(self, fecha: date) -> list[Observacion]:
        obs: list[Observacion] = []
        for nombre, fuente in self._fuentes:
            try:
                filas = list(fuente())
            except Exception as error:  # una fuente caída no tumba el cálculo
                log.warning("fuente de referencia %s omitida: %s", nombre, type(error).__name__)
                continue
            for fila in filas:
                observacion = normalizar_fila(fila, nombre, fecha)
                if observacion is not None:
                    obs.append(observacion)
        return obs

    def banda(self, clave: Clave, fecha: date) -> BandaDeReferencia | None:
        return calcular_banda(self.observaciones(fecha), clave, fecha, self._minimo)
