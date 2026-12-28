# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/precios.py
"""Constructor que carga la app por nombre.

PRECIOS_CONSTRUCTOR=infrastructure.composicion.precios:construir
"""

from __future__ import annotations

from src.infrastructure.composicion.fuentes_precios import Fuente, elegir


def construir() -> Fuente:
    """Fuente de precios según MADYPACK_FUENTE_PRECIOS. Sin argumentos, como exige el cargador."""
    return elegir()
