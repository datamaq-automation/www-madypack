# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/presenters/presentacion.py
"""Qué precio se muestra al público: política de presentación intercambiable (no un if disperso).

Vigente: `SoloNeto`, lo que el sitio muestra hoy (valor sin IVA). Otras políticas (neto y total,
solo total) son clases nuevas que se eligen en `PRESENTACION_VIGENTE`, sin tocar las rutas.
Cambiar la presentación que ve el público es decisión del dueño.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from src.domain.cotizaciones.value_objects import DesgloseIva


class PresentacionDePrecioPresenter(Protocol):
    def valor_publico(self, desglose: DesgloseIva) -> Decimal | None:
        """Lo que se publica como `valor_estimado`. None si no hay dato para mostrar."""
        ...


class SoloNetoPresenter:
    """Vigente: muestra el neto, como hoy. No depende de la alícuota."""

    def valor_publico(self, desglose: DesgloseIva) -> Decimal | None:
        return desglose.neto


PresentacionDePrecio = PresentacionDePrecioPresenter
SoloNeto = SoloNetoPresenter
PRESENTACION_VIGENTE: PresentacionDePrecio = SoloNetoPresenter()
