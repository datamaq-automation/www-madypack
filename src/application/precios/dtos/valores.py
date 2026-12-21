# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/dtos/valores.py
"""DTOs de valores vigentes de la lista de precios v2."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

PREFIJO = "lista"
CLAVE_MANIJAS = f"{PREFIJO}/manijas"
CLAVE_IMPRESION = f"{PREFIJO}/impresion"
CLAVE_MARGEN = f"{PREFIJO}/margen"
CLAVE_MARGEN_PISO = f"{PREFIJO}/margen_piso"
CLAVE_MARGEN_TECHO = f"{PREFIJO}/margen_techo"


def clave_base(papel: str, medida: str, gramaje: int) -> str:
    """Clave del costo base (papel, medida y gramaje, sin manijas ni impresión)."""
    return f"{PREFIJO}/base/{papel}/{medida}/{gramaje}"


@dataclass(frozen=True, slots=True)
class MargenDeListaResponse:
    margen: Decimal
    piso: Decimal
    techo: Decimal


@dataclass(frozen=True, slots=True)
class ValoresDeListaResponse:
    """Valores vigentes en una fecha. None = pendiente."""

    base: dict[tuple[str, str, int], Decimal | None]
    manijas: Decimal | None
    impresion: Decimal | None
    margen: MargenDeListaResponse | None

    @property
    def claves_pendientes(self) -> list[str]:
        pendientes = [clave_base(*t) for t, costo in self.base.items() if costo is None]
        if self.manijas is None:
            pendientes.append(CLAVE_MANIJAS)
        if self.impresion is None:
            pendientes.append(CLAVE_IMPRESION)
        if self.margen is None:
            pendientes.append(CLAVE_MARGEN)
        return pendientes


MargenDeLista = MargenDeListaResponse
ValoresDeLista = ValoresDeListaResponse
