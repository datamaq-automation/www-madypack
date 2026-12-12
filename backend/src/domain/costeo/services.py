# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios del costeo: papel, pegamento, mano de obra, sistemas de costo, rutas y vigencias."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from domain.catalogo.services import cutoff_cm
from domain.catalogo.value_objects import FormatoBolsa
from domain.costeo.repositories import (
    ParametrosDePegamento,
)
from domain.costeo.value_objects import (
    _CM2_POR_M2,
    _G_POR_KG,
    CENTAVO,
    CERO,
    FONDO,
    SOLAPA,
    Ruta,
)


def financieros_por_bolsa(
    importe_mensual: Decimal | None, bolsas_por_mes: Decimal | None
) -> Decimal | None:
    """Gastos financieros por bolsa: importe mensual / capacidad normal. None si falta algo."""
    if importe_mensual is None or bolsas_por_mes is None:
        return None
    if importe_mensual < 0:
        raise ValueError("un gasto financiero mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (importe_mensual / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def superficie_encolada_cm2(formato: FormatoBolsa, aplicacion: str, solapa_cm: Decimal) -> Decimal:
    if aplicacion == SOLAPA:
        return cutoff_cm(formato) * solapa_cm
    if aplicacion == FONDO:
        return formato.ancho_cm * formato.fuelle_cm
    raise ValueError(f"aplicación de pegamento desconocida: {aplicacion!r}")


def gramos_de_pegamento(
    formato: FormatoBolsa, aplicacion: str, solapa_cm: Decimal, parametros: ParametrosDePegamento
) -> Decimal:
    superficie = superficie_encolada_cm2(formato, aplicacion, solapa_cm)
    return superficie / _CM2_POR_M2 * parametros.cobertura_g_m2(aplicacion)


def costo_pegamento(
    formato: FormatoBolsa, solapa_cm: Decimal, parametros: ParametrosDePegamento
) -> Decimal:
    """Costo del pegamento por bolsa: solapa más fondo."""
    total = Decimal(0)
    for aplicacion in (SOLAPA, FONDO):
        gramos = gramos_de_pegamento(formato, aplicacion, solapa_cm, parametros)
        total += gramos / _G_POR_KG * parametros.precio_del_kilo_de_pegamento(aplicacion)
    return total


def costo_de_ruta(ruta: Ruta, costos_por_etapa: Mapping[str, Decimal | None]) -> Decimal | None:
    """Suma el costo por bolsa de las etapas. Si falta alguno, devuelve None (pendiente)."""
    total = Decimal(0)
    for etapa in ruta.etapas:
        costo = costos_por_etapa.get(etapa.nombre)
        if costo is None:
            return None
        total += costo
    return total


def costo_de_variante(
    sufijo: str,
    *,
    costo_manijas: Decimal | None,
    costo_impresion: Decimal | None,
) -> Decimal | None:
    if len(sufijo) != 3 or sufijo[0] not in "CS" or sufijo[1] != "M" or sufijo[2] not in "LI":
        raise ValueError(f"sufijo de variante inválido: {sufijo!r}")
    total = CERO
    if sufijo[0] == "C":
        if costo_manijas is None:
            return None
        total += costo_manijas
    if sufijo[2] == "I":
        if costo_impresion is None:
            return None
        total += costo_impresion
    return total
