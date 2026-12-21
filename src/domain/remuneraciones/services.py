# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/remuneraciones/services.py
"""Servicios de dominio de la remuneración: políticas de costo y el convenio más porcentaje."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from src.domain.remuneraciones.ports import (
    SalariosRepository,
)
from src.domain.remuneraciones.value_objects import (
    CENTAVO,
    BaseHoraria,
    Categoria,
    CostoLaboral,
    EscalaSalarial,
)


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

    def __init__(self, fuente: SalariosRepository) -> None:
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
