"""Catálogo de opciones del formulario. Fuente de verdad única del backend.

El frontend (index.html) repite estas listas: si cambian, hay que actualizar el HTML.
"""

from typing import Final

MEDIDAS: Final[tuple[str, ...]] = (
    "12 x 8 x 19 cm",
    "12 x 8 x 26 cm",
    "12 x 8 x 41 cm",
    "16 x 10 x 24 cm",
    "22 x 10 x 30 cm",
    "22 x 10 x 41 cm",
    "26 x 12 x 36 cm",
    "28 x 16 x 38 cm",
    "30 x 12 x 32 cm",
    "30 x 12 x 41 cm",
)
MANIJAS: Final[tuple[str, ...]] = ("Con manija", "Sin manija", "Mixto")
PAPELES: Final[tuple[str, ...]] = ("Kraft", "Blanco", "Mixto")
LOGOS: Final[tuple[str, ...]] = ("Con logo", "Sin logo", "Mixto")

CANTIDAD_MINIMA: Final[int] = 1000
CANTIDAD_MAXIMA: Final[int] = 10_000_000
