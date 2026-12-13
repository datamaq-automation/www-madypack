# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de dominio del catálogo: validación de formatos y enumeración de combinaciones."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from domain.catalogo.value_objects import (
    _MM_POR_CM,
    ANCHOS_MM,
    COLORES,
    CUTOFF_MAXIMO_CM,
    FUELLE_MAXIMO_MM,
    FUELLE_MINIMO_MM,
    GRAMAJES,
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    SOLAPA_MAXIMA_CM,
    SOLAPA_MINIMA_CM,
    Combinacion,
    FormatoBolsa,
    Medida,
)


def cutoff_cm(formato: FormatoBolsa) -> Decimal:
    """Largo de papel por bolsa: alto + fuelle/2 + 2."""
    return formato.alto_cm + formato.fuelle_cm / 2 + 2


def ancho_de_bobina_cm(formato: FormatoBolsa, solapa_cm: Decimal) -> Decimal:
    """Ancho de bobina: 2*ancho + 2*fuelle + solapa (la solapa va de 2 a 4 cm)."""
    if not SOLAPA_MINIMA_CM <= solapa_cm <= SOLAPA_MAXIMA_CM:
        raise ValueError(f"solapa fuera de rango (2 a 4 cm): {solapa_cm}")
    return 2 * formato.ancho_cm + 2 * formato.fuelle_cm + solapa_cm


def motivos_de_rechazo(formato: FormatoBolsa) -> tuple[str, ...]:
    """Reglas que el formato incumple; vacío si es presupuestable."""
    motivos: list[str] = []
    if formato.ancho_cm * _MM_POR_CM not in ANCHOS_MM:
        motivos.append(f"ancho no admitido: {formato.ancho_cm} cm")
    fuelle_mm = formato.fuelle_cm * _MM_POR_CM
    if not FUELLE_MINIMO_MM <= fuelle_mm <= FUELLE_MAXIMO_MM:
        motivos.append(f"fuelle fuera de 80 a 180 mm: {fuelle_mm} mm")
    if formato.alto_cm <= 0:
        motivos.append(f"alto no positivo: {formato.alto_cm} cm")
    elif cutoff_cm(formato) > CUTOFF_MAXIMO_CM:
        motivos.append(f"cutoff supera {CUTOFF_MAXIMO_CM} cm: {cutoff_cm(formato)}")
    if formato.gramaje not in GRAMAJES:
        motivos.append(f"gramaje no admitido: {formato.gramaje}")
    if formato.color not in COLORES:
        motivos.append(f"color no admitido: {formato.color!r}")
    return tuple(motivos)


def es_formato_valido(formato: FormatoBolsa) -> bool:
    return not motivos_de_rechazo(formato)


def todas_las_combinaciones() -> Iterator[Combinacion]:
    """Las combinaciones válidas del catálogo: 10 medidas x 2 manijas x 2 papeles x 2 logos."""
    for papel in PAPELES:
        for manija in MANIJAS:
            for texto in MEDIDAS:
                for logo in LOGOS:
                    yield Combinacion(papel, manija, Medida(texto), logo)
