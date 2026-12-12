# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor de cotizaciones: datos inmutables, enumeraciones y constantes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from domain.catalogo.value_objects import (
    Cantidad,
    Combinacion,
)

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


@dataclass(frozen=True, slots=True)
class LineaPedido:
    """Una línea del pedido: qué bolsa y cuántas unidades."""

    combinacion: Combinacion
    cantidad: Cantidad


@dataclass(frozen=True, slots=True)
class ValorEstimado:
    """Valor estimado de una conversión: monto en ARS sin IVA, canal y origen del precio."""

    monto: Decimal
    canal: str
    origen: str
    # Versión de la lista de precios con la que se calculó
    # (ver infrastructure.composicion.fuente_costo_mas_margen.version_de).
    # Interna: no sale en ninguna respuesta pública. Vacía si la fuente no la informa.
    version: str = ""

    def __post_init__(self) -> None:
        if self.monto < 0:
            raise ValueError(f"el monto no puede ser negativo: {self.monto}")


PATRON_TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


@dataclass(frozen=True, slots=True)
class Widget:
    url: str
    token: str
