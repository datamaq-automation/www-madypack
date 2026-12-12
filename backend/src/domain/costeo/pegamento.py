# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pegamento por bolsa (SPEC 11). Hipótesis geométrica, a validar midiendo tiradas.

La cola de la solapa cubre cutoff x ancho de solapa; la del fondo, ancho x fuelle.
Gramos = superficie (m²) x cobertura (g/m²). El consumo real no tiene registro histórico.
"""

from __future__ import annotations

from decimal import Decimal

from domain.catalogo.services import cutoff_cm
from domain.catalogo.value_objects import FormatoBolsa
from domain.costeo.parametros import ParametrosDePegamento

SOLAPA = "solapa"
FONDO = "fondo"
_CM2_POR_M2 = Decimal(10_000)
_G_POR_KG = Decimal(1_000)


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
