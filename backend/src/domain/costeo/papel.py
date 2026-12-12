# SPDX-License-Identifier: AGPL-3.0-or-later
"""Costo del papel por bolsa (SPEC 11). Medidas en cm, gramaje en g/m², pesos en gramos."""

from __future__ import annotations

from decimal import Decimal

from domain.catalogo.services import ancho_de_bobina_cm, cutoff_cm
from domain.catalogo.value_objects import FormatoBolsa
from domain.costeo.repositories import ParametrosDeCosteo

_CM2_POR_M2 = Decimal(10_000)
_G_POR_KG = Decimal(1_000)


def superficie_cm2(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Superficie de papel de una bolsa: ancho de bobina por cutoff."""
    return ancho_bobina_cm * cutoff_cm(formato)


def peso_teorico_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Peso de papel de una bolsa sin merma: superficie por gramaje."""
    return superficie_cm2(formato, ancho_bobina_cm) / _CM2_POR_M2 * formato.gramaje


def papel_comprado_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal, calidad: Decimal) -> Decimal:
    """Papel a comprar por bolsa buena: peso teórico dividido por Q."""
    if not 0 < calidad <= 1:
        raise ValueError(f"calidad fuera de (0, 1]: {calidad}")
    return peso_teorico_g(formato, ancho_bobina_cm) / calidad


def costo_papel(
    formato: FormatoBolsa,
    parametros: ParametrosDeCosteo,
    bolsas: int,
    ancho_bobina_cm: Decimal | None = None,
) -> Decimal:
    """Costo del papel por bolsa buena de una tirada de `bolsas` (define Q).

    Sin ancho de bobina explícito usa la solapa por defecto.
    """
    if ancho_bobina_cm is None:
        ancho_bobina_cm = ancho_de_bobina_cm(formato, parametros.solapa_cm())
    gramos = papel_comprado_g(formato, ancho_bobina_cm, parametros.calidad(bolsas))
    return gramos / _G_POR_KG * parametros.precio_del_kilo_de_papel(formato.color)
