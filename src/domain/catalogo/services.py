# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de dominio del catálogo: validación de formatos y enumeración de combinaciones."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from domain.catalogo.value_objects import (
    _MM_POR_CM,
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    Combinacion,
    FormatoBolsa,
    LimitesMaquina,
    Medida,
)


def cutoff_cm(formato: FormatoBolsa) -> Decimal:
    """Largo de papel por bolsa: alto + fuelle/2 + 2."""
    return formato.alto_cm + formato.fuelle_cm / 2 + 2


def ancho_de_bobina_cm(
    formato: FormatoBolsa, solapa_cm: Decimal, limites: LimitesMaquina
) -> Decimal:
    """Ancho de bobina: 2*ancho + 2*fuelle + solapa (la solapa, dentro de los límites)."""
    if not limites.solapa_minima_cm <= solapa_cm <= limites.solapa_maxima_cm:
        raise ValueError(
            f"solapa fuera de rango ({limites.solapa_minima_cm} a {limites.solapa_maxima_cm} cm): "
            f"{solapa_cm}"
        )
    return 2 * formato.ancho_cm + 2 * formato.fuelle_cm + solapa_cm


def motivos_de_rechazo(formato: FormatoBolsa, limites: LimitesMaquina) -> tuple[str, ...]:
    """Reglas que el formato incumple; vacío si es presupuestable."""
    motivos: list[str] = []
    if formato.ancho_cm * _MM_POR_CM not in limites.anchos_mm:
        motivos.append(f"ancho no admitido: {formato.ancho_cm} cm")
    fuelle_mm = formato.fuelle_cm * _MM_POR_CM
    if not limites.fuelle_minimo_mm <= fuelle_mm <= limites.fuelle_maximo_mm:
        motivos.append(
            f"fuelle fuera de {limites.fuelle_minimo_mm} a {limites.fuelle_maximo_mm} mm: "
            f"{fuelle_mm} mm"
        )
    if formato.alto_cm <= 0:
        motivos.append(f"alto no positivo: {formato.alto_cm} cm")
    elif cutoff_cm(formato) > limites.cutoff_maximo_cm:
        motivos.append(f"cutoff supera {limites.cutoff_maximo_cm} cm: {cutoff_cm(formato)}")
    if formato.gramaje not in limites.gramajes:
        motivos.append(f"gramaje no admitido: {formato.gramaje}")
    if formato.color not in limites.colores:
        motivos.append(f"color no admitido: {formato.color!r}")
    return tuple(motivos)


def es_formato_valido(formato: FormatoBolsa, limites: LimitesMaquina) -> bool:
    return not motivos_de_rechazo(formato, limites)


def todas_las_combinaciones() -> Iterator[Combinacion]:
    """Las combinaciones válidas del catálogo: 10 medidas x 2 manijas x 2 papeles x 2 logos."""
    for papel in PAPELES:
        for manija in MANIJAS:
            for texto in MEDIDAS:
                for logo in LOGOS:
                    yield Combinacion(papel, manija, Medida(texto), logo)
