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

from catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from presupuestador.costeo.dominio.variantes.costo_por_variante import costo_de_variante
from presupuestador.precios.dominio.correspondencia_sku import (
    gramaje_de_combinacion,
    sku_de_combinacion,
)
from presupuestador.precios.dominio.sku import Sku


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


def precio_de_sku(costo: Decimal | None, margen: Decimal | None) -> Decimal | None:
    """Precio de lista. Sin costo o sin margen, pendiente (None). La fórmula la fija el dueño."""
    if costo is None or margen is None:
        return None
    raise NotImplementedError(
        "la fórmula de precio a partir del costo y el margen la fija el dueño"
    )


def _sufijo(sku: Sku) -> str:
    return sku.sufijo


def precios_por_sku(costos: CostosDeBolsa, margen: Decimal | None) -> dict[str, Decimal | None]:
    """Precio de cada SKU de las 88 combinaciones; pendiente si falta un dato."""
    precios: dict[str, Decimal | None] = {}
    for papel, medida, manija, logo in product(PAPELES, MEDIDAS, MANIJAS, LOGOS):
        sku = sku_de_combinacion(papel=papel, medida=medida, manija=manija, logo=logo)
        costo = costo_de_sku(papel, medida, manija, logo, costos)
        precios[sku] = precio_de_sku(costo, margen)
    return precios
