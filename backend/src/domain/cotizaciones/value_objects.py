# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor de cotizaciones: datos inmutables, enumeraciones y constantes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DesgloseIva:
    """Neto, alícuota, IVA y total como campos separados. None = dato pendiente."""

    neto: Decimal | None
    alicuota: Decimal | None
    iva: Decimal | None
    total: Decimal | None

    @classmethod
    def desde_neto(cls, neto: Decimal | None, alicuota: Decimal | None) -> DesgloseIva:
        if neto is None:
            return cls(neto=None, alicuota=alicuota, iva=None, total=None)
        if neto < 0:
            raise ValueError("el neto no puede ser negativo")
        if alicuota is None:
            return cls(neto=neto, alicuota=None, iva=None, total=None)
        if alicuota < 0:
            raise ValueError("la alícuota no puede ser negativa")
        iva = (neto * alicuota).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        return cls(neto=neto, alicuota=alicuota, iva=iva, total=neto + iva)


MAX_RESENAS = 3


@dataclass(frozen=True, slots=True)
class Resena:
    autor: str
    estrellas: int
    texto: str
    fecha: str


@dataclass(frozen=True, slots=True)
class Resenas:
    promedio: float | None
    total: int
    url: str
    resenas: tuple[Resena, ...]

    @staticmethod
    def vacia() -> Resenas:
        """Sin reseñas: el front sigue sin la sección y deja solo el enlace a Google."""
        return Resenas(promedio=None, total=0, url="", resenas=())


PLAZO_DATOS_MESES = 12

PLAZO_IP = timedelta(days=90)

# Asistente «Cotizá online» (SPEC 20): conversaciones y mensajes no entendidos. Decisión del dueño
# (06/12/2026). No depende de RETENCION_COTIZACIONES_MESES: cambiar uno no cambia el otro.
PLAZO_ASISTENTE_MESES = 12
