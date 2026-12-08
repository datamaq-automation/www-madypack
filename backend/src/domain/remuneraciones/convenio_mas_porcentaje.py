# SPDX-License-Identifier: AGPL-3.0-or-later
"""ConvenioMasPorcentaje: el convenio es el PISO; un porcentaje acotado lo supera.

Reglas:
- El porcentaje no puede ser negativo: nunca se paga debajo del convenio.
- Tiene un techo parametrizable: por encima del techo es error, no se recorta en silencio.
- Sin porcentaje definido, el costo queda pendiente (None): no se usa un porcentaje inventado.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from domain.remuneraciones.escala import CENTAVO, BaseHoraria, Categoria, CostoLaboral
from domain.remuneraciones.politicas import PoliticaConvenio


class ConvenioMasPorcentaje:
    nombre = "convenio-mas-porcentaje"

    def __init__(
        self,
        convenio: PoliticaConvenio,
        porcentaje: Decimal | None,
        techo: Decimal,
    ) -> None:
        if techo < 0:
            raise ValueError("el techo del porcentaje no puede ser negativo")
        if porcentaje is not None and not Decimal(0) <= porcentaje <= techo:
            raise ValueError("el porcentaje debe estar entre 0 y el techo configurado")
        self._convenio = convenio
        self._porcentaje = porcentaje
        self._techo = techo

    def costo(self, categoria: Categoria, base: BaseHoraria, fecha: date) -> CostoLaboral | None:
        if self._porcentaje is None:
            return None  # pendiente del dueño: no se inventa el porcentaje
        base_convenio = self._convenio.costo(categoria, base, fecha)
        if base_convenio is None:
            return None
        mensual = (base_convenio.mensual * (1 + self._porcentaje)).quantize(
            CENTAVO, rounding=ROUND_HALF_UP
        )
        hora = (mensual / Decimal(base.horas)).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        return CostoLaboral(
            categoria=categoria.numero,
            mensual=mensual,
            hora=hora,
            politica=self.nombre,
            version=f"{base_convenio.version};porcentaje-acotado",
        )
