# SPDX-License-Identifier: AGPL-3.0-or-later
"""Costo por SKU y por descartable a partir de los costos cargados. Sin dato, es None (pendiente).

Un SKU de bolsa cuesta su base (papel, medida, gramaje) más lo que su variante lleva:
manijas (C) e impresión (I). Un descartable cuesta lo cargado para su modelo. Nunca cero por un dato
faltante. La fórmula de precio la fija el dueño: hasta entonces `precio_de_sku` falla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import product

from domain.catalogo.value_objects import LOGOS, MANIJAS, MEDIDAS, PAPELES
from domain.costeo.variantes.costo_por_variante import costo_de_variante
from domain.precios.correspondencia_sku import (
    gramaje_de_combinacion,
    sku_de_combinacion,
)
from domain.precios.sku import Sku


@dataclass(frozen=True, slots=True)
class CostosDeBolsa:
    """Costos cargados. Un None deja pendiente el costo que lo usa."""

    base: Mapping[
        tuple[str, str, int], Decimal | None
    ]  # (papel, medida, gramaje) -> costo sin variante
    manijas: Decimal | None
    impresion: Decimal | None
    descartables: Mapping[str, Decimal | None]  # modelo -> costo del descartable


def costo_de_sku(
    papel: str, medida: str, manija: str, logo: str, costos: CostosDeBolsa
) -> Decimal | None:
    """Costo del SKU de la combinación, o None si falta algún dato."""
    sku = Sku.desde_codigo(sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo))
    base = costos.base.get((papel, medida, gramaje_de_combinacion(papel, medida, manija, logo)))
    if base is None:
        return None
    variante = costo_de_variante(
        _sufijo(sku), costo_manijas=costos.manijas, costo_impresion=costos.impresion
    )
    if variante is None:
        return None
    return base + variante


def costo_de_descartable(modelo: str, costos: CostosDeBolsa) -> Decimal | None:
    """Costo del descartable DESC-<MODELO>, o None si no está cargado."""
    return costos.descartables.get(modelo)


MARGEN_MINIMO = Decimal("0")
MARGEN_MAXIMO = Decimal(
    "0.30"
)  # rango del margen de ganancia (sobre costo completo), según el dueño


@dataclass(frozen=True, slots=True)
class ParametrosDeMargen:
    """Margen fijo con piso y techo, y decimales del redondeo. Vienen del repositorio de valores."""

    margen: Decimal
    piso: Decimal
    techo: Decimal
    decimales: int = 2

    def __post_init__(self) -> None:
        for nombre, valor in (("margen", self.margen), ("piso", self.piso), ("techo", self.techo)):
            if not (MARGEN_MINIMO <= valor <= MARGEN_MAXIMO):
                raise ValueError(
                    f"el {nombre} de ganancia debe estar entre 0 % y 30 % (recibido {valor})"
                )
        if not (self.piso <= self.techo):
            raise ValueError("el piso no puede superar al techo del margen")
        if self.decimales < 0:
            raise ValueError("los decimales del redondeo no pueden ser negativos")

    @property
    def margen_aplicado(self) -> Decimal:
        return min(max(self.margen, self.piso), self.techo)


def precio_neto(costo: Decimal, parametros: ParametrosDeMargen) -> Decimal:
    """Precio neto sin IVA: costo por (1 + margen acotado), redondeado a los decimales."""
    bruto = costo * (Decimal(1) + parametros.margen_aplicado)
    return bruto.quantize(Decimal(1).scaleb(-parametros.decimales), rounding=ROUND_HALF_UP)


def con_iva(neto: Decimal, alicuota: Decimal) -> Decimal:
    """Precio para presentar con IVA. Solo presentación: el neto es el que se guarda."""
    return (neto * (Decimal(1) + alicuota)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def precio_con_piso_de_contribucion(precio: Decimal, costo_variable: Decimal) -> Decimal:
    """Protección técnica: el precio no queda por debajo del costo variable."""
    return max(precio, costo_variable)


def precio_de_sku(
    costo: Decimal | None,
    parametros: ParametrosDeMargen | None,
    costo_variable: Decimal | None = None,
) -> Decimal | None:
    """Precio neto del SKU. Sin costo o sin margen cargado, pendiente (None): nunca cero.

    Con costo variable, el piso de contribución aplica (el precio no baja de ese costo).
    Sin costo variable, el piso espera ese dato.
    """
    if costo is None or parametros is None:
        return None
    neto = precio_neto(costo, parametros)
    if costo_variable is None:
        return neto
    return precio_con_piso_de_contribucion(neto, costo_variable)


def _sufijo(sku: Sku) -> str:
    return sku.sufijo


def precios_por_sku(
    costos: CostosDeBolsa, parametros: ParametrosDeMargen | None
) -> dict[str, Decimal | None]:
    """Precio de cada SKU de las 88 combinaciones; pendiente si falta un dato."""
    precios: dict[str, Decimal | None] = {}
    for papel, medida, manija, logo in product(PAPELES, MEDIDAS, MANIJAS, LOGOS):
        sku = sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo)
        costo = costo_de_sku(papel, medida, manija, logo, costos)
        precios[sku] = precio_de_sku(costo, parametros)
    return precios
