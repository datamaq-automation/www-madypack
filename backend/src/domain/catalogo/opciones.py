# SPDX-License-Identifier: AGPL-3.0-or-later
"""Catálogo de opciones del formulario. Fuente de verdad única del backend.

El frontend (index.html) repite estas listas: si cambian, hay que actualizar el HTML.
"""

from typing import Final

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
