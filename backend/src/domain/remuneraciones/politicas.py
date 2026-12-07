# SPDX-License-Identifier: AGPL-3.0-or-later
"""Políticas salariales: cuánto cuesta un puesto de una categoría (estrategias intercambiables).

- PoliticaReal: lo que se paga hoy, leído de una fuente de salarios con vigencia (puerto
    FuenteDeSalarios).
- PoliticaConvenio: la escala de la paritaria vigente en la fecha (EscalaSalarial).
- Sin política definida, el costo es None («pendiente»): nunca cero ni un valor inventado.

Costeo no sabe qué política se usó: recibe un CostoLaboral y la política queda registrada en el
resultado.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from domain.remuneraciones.escala import (
    CENTAVO,
    BaseHoraria,
    Categoria,
    CostoLaboral,
    EscalaSalarial,
)


class FuenteDeSalarios(Protocol):
    """Puerto: el mensual pagado a una categoría en una fecha, con su versión. None si no hay
    dato."""

    def mensual(self, categoria: int, fecha: date) -> tuple[Decimal, str] | None: ...


class PoliticaSalarial(Protocol):
    nombre: str

    def costo(
        self, categoria: Categoria, base: BaseHoraria, fecha: date
    ) -> CostoLaboral | None: ...


def _hora(mensual: Decimal, base: BaseHoraria) -> Decimal:
    return (mensual / Decimal(base.horas)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


class PoliticaReal:
    """Lo que se paga hoy (por debajo del convenio, según el dueño). Viene de la fuente de
    salarios."""

    nombre = "real"

    def __init__(self, fuente: FuenteDeSalarios) -> None:
        self._fuente = fuente

    def costo(self, categoria: Categoria, base: BaseHoraria, fecha: date) -> CostoLaboral | None:
        dato = self._fuente.mensual(categoria.numero, fecha)
        if dato is None:
            return None
        mensual, version = dato
        return CostoLaboral(
            categoria=categoria.numero,
            mensual=mensual,
            hora=_hora(mensual, base),
            politica=self.nombre,
            version=version,
        )


class PoliticaConvenio:
    """La escala de la paritaria vigente en la fecha: la escala con la fecha de inicio más
    reciente."""

    nombre = "convenio"

    def __init__(self, escalas: Sequence[EscalaSalarial]) -> None:
        self._escalas = sorted(escalas, key=lambda e: e.desde)

    def costo(self, categoria: Categoria, base: BaseHoraria, fecha: date) -> CostoLaboral | None:
        vigentes = [e for e in self._escalas if e.desde <= fecha]
        if not vigentes:
            return None
        escala = vigentes[-1]
        mensual = escala.mensual(categoria)
        if mensual is None:
            return None
        return CostoLaboral(
            categoria=categoria.numero,
            mensual=mensual,
            hora=escala.hora(categoria, base),
            politica=self.nombre,
            version=f"convenio;desde={escala.desde.isoformat()}",
        )


def costo_con_politica(
    politica: PoliticaSalarial | None,
    categoria: Categoria,
    base: BaseHoraria,
    fecha: date,
) -> CostoLaboral | None:
    """Sin política definida, no hay costo: queda «pendiente» (None), nunca cero."""
    if politica is None:
        return None
    return politica.costo(categoria, base, fecha)
