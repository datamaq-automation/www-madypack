# SPDX-License-Identifier: AGPL-3.0-or-later
"""Formato de bolsa para el costeo (SPEC 11) y su Specification de validez.

Unidad: todas las medidas del dominio están en centímetros, como `Decimal`. Los milímetros
(anchos de máquina, fuelle) se convierten en el borde con `FormatoBolsa.desde_mm`.
Solo se validan las reglas confirmadas por el dueño; el cutoff mínimo sigue pendiente.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

ANCHOS_MM: tuple[int, ...] = (125, 160, 220, 260, 280, 300)
FUELLE_MINIMO_MM = 80
FUELLE_MAXIMO_MM = 180
CUTOFF_MAXIMO_CM = Decimal(53)
GRAMAJES: tuple[int, ...] = (80, 100)
COLORES: tuple[str, ...] = ("marron", "blanco")
SOLAPA_MINIMA_CM = Decimal(2)
SOLAPA_MAXIMA_CM = Decimal(4)
_MM_POR_CM = Decimal(10)


@dataclass(frozen=True, slots=True)
class FormatoBolsa:
    """Ancho, alto y fuelle en cm; gramaje en g/m²; color del papel. No valida por sí solo."""

    ancho_cm: Decimal
    alto_cm: Decimal
    fuelle_cm: Decimal
    gramaje: int
    color: str

    @classmethod
    def desde_mm(
        cls, ancho_mm: int, alto_mm: int, fuelle_mm: int, gramaje: int, color: str
    ) -> FormatoBolsa:
        return cls(
            Decimal(ancho_mm) / _MM_POR_CM,
            Decimal(alto_mm) / _MM_POR_CM,
            Decimal(fuelle_mm) / _MM_POR_CM,
            gramaje,
            color,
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
