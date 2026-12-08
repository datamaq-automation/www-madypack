# SPDX-License-Identifier: AGPL-3.0-or-later
"""Variable de competencia del margen, ligada a la clave de la bolsa (medida, papel, tramo).

Solo interfaz (#305). Sin banda real no ajusta: devuelve None (pendiente). La banda real espera la
lista de competidores del dueño. La fórmula con banda la fija el dueño; hasta entonces falla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from domain.precios.referencias import Clave, ReferenciaDeMercado


@dataclass(frozen=True, slots=True)
class VariableCompetencia:
    clave: Clave
    referencias: ReferenciaDeMercado
    fecha: date

    @property
    def nombre(self) -> str:
        return "competencia"

    @property
    def necesita(self) -> frozenset[str]:
        return frozenset({"precio_propio"})

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        banda = self.referencias.banda(self.clave, self.fecha)
        if banda is None:
            return None
        raise NotImplementedError("la fórmula de ajuste por competencia la fija el dueño")
