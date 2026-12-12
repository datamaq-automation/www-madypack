# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mano de obra por bolsa buena (SPEC 11): fórmula del OEE aplicada a cada componente.

Bolsas buenas por hora = velocidad ideal x A x P x Q. El costo por bolsa es el de la hora
dividido por esa tasa, más la preparación de la tirada repartida entre sus bolsas.
Solo la parte variable entra al costo marginal; la fija es informativa.
"""

from __future__ import annotations

from decimal import Decimal

from domain.costeo.repositories import ParametrosDeCosteo, ParametrosDeManoDeObra


def bolsas_buenas_por_hora(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    tasa = (
        produccion.velocidad_ideal_por_hora(maquina)
        * produccion.disponibilidad(maquina)
        * produccion.performance(maquina)
        * calidad.calidad(bolsas)
    )
    if tasa <= 0:
        raise ValueError(f"la máquina {maquina!r} no produce bolsas buenas por hora")
    return tasa


def _por_bolsa(
    costo_hora: Decimal,
    maquina: str,
    bolsas: int,
    produccion: ParametrosDeManoDeObra,
    calidad: ParametrosDeCosteo,
) -> Decimal:
    if bolsas <= 0:
        raise ValueError(f"la tirada debe tener bolsas: {bolsas}")
    tasa = bolsas_buenas_por_hora(maquina, bolsas, produccion, calidad)
    preparacion = produccion.horas_de_preparacion(maquina) / bolsas
    return costo_hora * (preparacion + 1 / tasa)


def mano_de_obra_variable(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    """Mano de obra variable por bolsa buena: entra al costo marginal."""
    return _por_bolsa(produccion.costo_hora_variable(maquina), maquina, bolsas, produccion, calidad)


def mano_de_obra_fija_absorbida(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    """Mano de obra fija absorbida por bolsa buena: costo estándar, solo informativo."""
    return _por_bolsa(produccion.costo_hora_fijo(maquina), maquina, bolsas, produccion, calidad)
