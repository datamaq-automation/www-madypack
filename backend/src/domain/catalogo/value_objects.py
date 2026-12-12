# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del catálogo: medida, cantidad, combinación de bolsa y opciones del formulario.

Las opciones son la fuente de verdad del backend. Una combinación válida es la clave para buscar
un precio (papel + manija + medida + logo). El frontend (index.html) repite estas listas: si cambian,
hay que actualizar el HTML.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Medida:
    """Una medida del catálogo, en el texto que muestra el formulario (ancho x fuelle x largo)."""

    texto: str

    def __post_init__(self) -> None:
        # Compatibilidad: un texto anterior (p. ej. de una cotización guardada) se lleva al actual.
        if self.texto in TEXTOS_ANTERIORES:
            object.__setattr__(self, "texto", TEXTOS_ANTERIORES[self.texto])
        if self.texto not in MEDIDAS:
            raise ValueError(f"medida fuera de catálogo: {self.texto!r}")


@dataclass(frozen=True, slots=True)
class Cantidad:
    """Unidades de una línea. Cero es válido; negativas o por encima del tope, no."""

    unidades: int

    def __post_init__(self) -> None:
        if not 0 <= self.unidades <= CANTIDAD_MAXIMA:
            raise ValueError(f"cantidad fuera de rango: {self.unidades}")


@dataclass(frozen=True, slots=True)
class Combinacion:
    """Una bolsa del catálogo: papel, manija, medida y logo, todos dentro de sus opciones."""

    papel: str
    manija: str
    medida: Medida
    logo: str

    def __post_init__(self) -> None:
        _exigir("papel", self.papel, PAPELES)
        _exigir("manija", self.manija, MANIJAS)
        _exigir("logo", self.logo, LOGOS)


def _exigir(campo: str, valor: str, opciones: tuple[str, ...]) -> None:
    if valor not in opciones:
        raise ValueError(f"{campo} fuera de catálogo: {valor!r}")


MEDIDAS: Final[tuple[str, ...]] = (
    "12,5 x 8 x 19 cm",
    "12,5 x 8 x 26 cm",
    "12,5 x 8 x 40 cm",
    "12,5 x 8 x 41 cm",
    "16 x 10 x 24 cm",
    "22 x 10 x 30 cm",
    "22 x 10 x 41 cm",
    "26 x 12 x 36 cm",
    "28 x 16 x 38 cm",
    "30 x 12 x 32 cm",
    "30 x 12 x 41 cm",
)


# Textos anteriores de las medidas «12» (nominal 12 cm). Se aceptan al leer cotizaciones guardadas y
# en el cálculo; nunca se muestran ni se aceptan como opción nueva. Decisión del dueño, 29/11/2026.
TEXTOS_ANTERIORES: Final[dict[str, str]] = {
    "12 x 8 x 19 cm": "12,5 x 8 x 19 cm",
    "12 x 8 x 26 cm": "12,5 x 8 x 26 cm",
    "12 x 8 x 41 cm": "12,5 x 8 x 41 cm",
}


MANIJAS: Final[tuple[str, ...]] = ("Con manija", "Sin manija")


PAPELES: Final[tuple[str, ...]] = ("Kraft marrón", "Kraft blanco")


LOGOS: Final[tuple[str, ...]] = ("Sin logo", "Con logo")


MAX_BOLSAS: Final[int] = 10


# Mínimo de venta sobre el total del pedido. Es informativo: el frontend avisa y no bloquea el
# envío, así que la validación no lo exige (docs/para-el-backend.md, sección 2).
CANTIDAD_MINIMA: Final[int] = 1000


# Tope por línea del pedido: descarta valores absurdos.
CANTIDAD_MAXIMA: Final[int] = 10_000_000
