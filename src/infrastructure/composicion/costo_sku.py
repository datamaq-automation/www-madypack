# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/costo_sku.py
"""Costo por SKU y por descartable a partir de los costos cargados. Sin dato, es None (pendiente).

Un SKU de bolsa cuesta su base (papel, medida, gramaje) más lo que su variante lleva:
manijas (C) e impresión (I). Un descartable cuesta lo cargado para su modelo. Nunca cero por un dato
faltante. La fórmula de precio la fija el dueño: hasta entonces `precio_de_sku` falla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from itertools import product

from src.domain.compartido.value_objects import Catalogo
from src.domain.costeo.services import costo_de_variante
from src.domain.precios.services import (
    gramaje_de_combinacion,
    sku_de_combinacion,
)
from src.domain.precios.value_objects import (
    MARGEN_MAXIMO,
    MARGEN_MINIMO,
    ParametrosDeMargen,
    Sku,
    con_iva,
    precio_con_piso_de_contribucion,
    precio_de_sku,
    precio_neto,
)

__all__ = [
    "MARGEN_MAXIMO",
    "MARGEN_MINIMO",
    "CostosDeBolsa",
    "ParametrosDeMargen",
    "con_iva",
    "costo_de_descartable",
    "costo_de_sku",
    "precio_con_piso_de_contribucion",
    "precio_de_sku",
    "precio_neto",
    "precios_por_sku",
]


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


def _sufijo(sku: Sku) -> str:
    return sku.sufijo


def precios_por_sku(
    costos: CostosDeBolsa, parametros: ParametrosDeMargen | None, catalogo: Catalogo
) -> dict[str, Decimal | None]:
    """Precio de cada SKU de las combinaciones del catálogo; pendiente si falta un dato."""
    precios: dict[str, Decimal | None] = {}
    for papel, medida, manija, logo in product(
        catalogo.papeles, catalogo.medidas, catalogo.manijas, catalogo.logos
    ):
        sku = sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo)
        costo = costo_de_sku(papel, medida, manija, logo, costos)
        precios[sku] = precio_de_sku(costo, parametros)
    return precios
