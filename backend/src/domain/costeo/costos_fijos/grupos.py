# SPDX-License-Identifier: AGPL-3.0-or-later
"""Costos fijos en tres grupos (decisión del dueño): mano de obra, electricidad y costos fijos
administrativos.

Los datos salen del contador como balance mensual de 12 meses, por asientos de Xubio con el campo
`grupo`.
Cada grupo se reparte por bolsa con la capacidad normal: gasto mensual promedio / bolsas por mes.

Mapeo a los elementos del costo (decisión técnica, con su alternativa):
- electricidad → indirectos de producción (siempre).
- costos fijos administrativos → administración (siempre).
- mano de obra → indirecta de producción si el centro de costo es de producción; administración si
es de
  administración. Alternativa descartada: todo a indirectos de producción, que mezcla el costo de
  oficina
  con la planta. Sin centro de costo, el grupo queda pendiente.
Comercialización y financieros no son grupos todavía (pendiente del dueño): no se inventan.

Sin dato, todo es pendiente (None): nunca se suma cero.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

CENTAVO = Decimal("0.01")


class GrupoDeCosto(Enum):
    MANO_DE_OBRA = "mano_de_obra"
    ELECTRICIDAD = "electricidad"
    ADMINISTRATIVOS = "administrativos"


class CentroDeCosto(Enum):
    PRODUCCION = "produccion"
    ADMINISTRACION = "administracion"


class ElementoDelCosto(Enum):
    INDIRECTOS_DE_PRODUCCION = "indirectos_de_produccion"
    ADMINISTRACION = "administracion"


def elemento_del_grupo(
    grupo: GrupoDeCosto, centro: CentroDeCosto | None
) -> ElementoDelCosto | None:
    """A qué elemento del costo va cada grupo. None si falta el centro para mano de obra
    (pendiente)."""
    if grupo is GrupoDeCosto.ELECTRICIDAD:
        return ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    if grupo is GrupoDeCosto.ADMINISTRATIVOS:
        return ElementoDelCosto.ADMINISTRACION
    if centro is None:
        return None
    if centro is CentroDeCosto.PRODUCCION:
        return ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    return ElementoDelCosto.ADMINISTRACION


@dataclass(frozen=True, slots=True)
class GastoMensualPromedio:
    """Promedio mensual de un grupo, calculado sobre 12 meses del balance. None = falta el dato."""

    grupo: GrupoDeCosto
    importe: Decimal | None
    centro: CentroDeCosto | None


def reparto_por_bolsa(
    gasto: GastoMensualPromedio,
    bolsas_por_mes: Decimal | None,
) -> Decimal | None:
    """Costo del grupo por bolsa: gasto mensual / capacidad normal (bolsas por mes). None si falta
    algo."""
    if gasto.importe is None or bolsas_por_mes is None:
        return None
    if gasto.importe < 0:
        raise ValueError("un gasto mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (gasto.importe / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def costos_por_elemento(
    gastos: dict[GrupoDeCosto, GastoMensualPromedio],
    bolsas_por_mes: Decimal | None,
) -> dict[ElementoDelCosto, Decimal | None]:
    """Costo fijo por bolsa de cada elemento. Si falta un grupo que aporta, el elemento queda
    pendiente.

    Un grupo ausente pone pendientes a todos los elementos que podría alimentar: mano de obra puede
    ir a
    indirectos o a administración, así que sin ella ninguno de los dos se calcula.
    """
    resultado: dict[ElementoDelCosto, Decimal | None] = {e: Decimal(0) for e in ElementoDelCosto}
    for grupo in GrupoDeCosto:
        posibles = [e for e in ElementoDelCosto if _puede_alimentar(grupo, e)]
        gasto = gastos.get(grupo)
        if gasto is None:
            for e in posibles:
                resultado[e] = None
            continue
        elemento = elemento_del_grupo(grupo, gasto.centro)
        if elemento is None:
            for e in posibles:
                resultado[e] = None
            continue
        valor = reparto_por_bolsa(gasto, bolsas_por_mes)
        actual = resultado[elemento]
        if actual is None:
            continue
        resultado[elemento] = None if valor is None else actual + valor
    return resultado


def _puede_alimentar(grupo: GrupoDeCosto, elemento: ElementoDelCosto) -> bool:
    if grupo is GrupoDeCosto.MANO_DE_OBRA:
        return True
    if grupo is GrupoDeCosto.ELECTRICIDAD:
        return elemento is ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    return elemento is ElementoDelCosto.ADMINISTRACION
