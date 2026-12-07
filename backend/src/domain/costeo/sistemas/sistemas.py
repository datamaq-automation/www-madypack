# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sistemas de costo: estrategias que deciden qué elementos entran en el costo.

Cada sistema declara su alcance (qué grupos de elementos incluye). El costo suma solo esos.
Si falta cualquiera, el costo queda pendiente (None): nunca se suma un cero en su lugar.

Decisión del dueño (29/11/2026): el vigente es «completo normalizado integral». Los otros cuatro
quedan como estrategias disponibles, sin cablear. Agregar uno no cambia a los existentes.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Protocol


class Alcance(Enum):
    VARIABLE = "variable"  # solo lo que varía con la producción
    PRODUCCION = "produccion"  # producción, con indirectos de producción absorbidos
    ADMINISTRACION = "administracion"  # administración
    COMERCIALIZACION = "comercializacion"
    FINANCIEROS = "financieros"


_VARIABLES = frozenset(
    {
        "papel",
        "pegamento",
        "mano_de_obra_directa",
        "manija_y_logo",
        "tercerizacion",
        "cuerdas_y_manijas",
    }
)
_PRODUCCION = _VARIABLES | {"indirectos_de_produccion"}


@dataclass(frozen=True, slots=True)
class ElementosDelCosto:
    """Un valor por elemento. None = pendiente (falta el dato). Nunca cero por defecto."""

    papel: Decimal | None = None
    pegamento: Decimal | None = None
    mano_de_obra_directa: Decimal | None = None
    manija_y_logo: Decimal | None = None
    tercerizacion: Decimal | None = None  # cortado e impresión externos (talleres)
    cuerdas_y_manijas: Decimal | None = None  # cuerdas retorcidas y confección de manijas
    indirectos_de_produccion: Decimal | None = None
    administracion: Decimal | None = None
    comercializacion: Decimal | None = None
    # Gastos financieros: fuera del costo de producto; ver DesgloseDelPrecio.
    financieros: Decimal | None = None

    def valores(self) -> dict[str, Decimal | None]:
        return {
            "papel": self.papel,
            "pegamento": self.pegamento,
            "mano_de_obra_directa": self.mano_de_obra_directa,
            "manija_y_logo": self.manija_y_logo,
            "tercerizacion": self.tercerizacion,
            "cuerdas_y_manijas": self.cuerdas_y_manijas,
            "indirectos_de_produccion": self.indirectos_de_produccion,
            "administracion": self.administracion,
            "comercializacion": self.comercializacion,
            "financieros": self.financieros,
        }


def elementos_del_alcance(alcance: Alcance) -> frozenset[str]:
    """Qué elementos incluye cada alcance."""
    if alcance is Alcance.VARIABLE:
        return _VARIABLES
    if alcance is Alcance.PRODUCCION:
        return _PRODUCCION
    if alcance is Alcance.ADMINISTRACION:
        return frozenset({"administracion"})
    if alcance is Alcance.COMERCIALIZACION:
        return frozenset({"comercializacion"})
    return frozenset({"financieros"})


def total_del_alcance(elementos: ElementosDelCosto, alcance: frozenset[str]) -> Decimal | None:
    """Suma los elementos del alcance. Si falta alguno, devuelve None (incompleto, no suma cero)."""
    valores = elementos.valores()
    total = Decimal(0)
    for nombre in alcance:
        valor = valores.get(nombre)
        if valor is None:
            return None  # pendiente: no se suma un cero en su lugar
        total += valor
    return total


class SistemaDeCosto(Protocol):
    @property
    def nombre(self) -> str: ...

    @property
    def alcance(self) -> frozenset[str]: ...

    def costo(self, elementos: ElementosDelCosto) -> Decimal | None: ...


@dataclass(frozen=True, slots=True)
class _Sistema:
    nombre: str
    alcance: frozenset[str]

    def costo(self, elementos: ElementosDelCosto) -> Decimal | None:
        return total_del_alcance(elementos, self.alcance)


# Estrategias. El vigente es el integral normalizado; los demás existen sin cablear.
COMPLETO_POR_ABSORCION: SistemaDeCosto = _Sistema(
    "completo-por-absorcion", elementos_del_alcance(Alcance.PRODUCCION)
)
# El integral es el costo de producto: producción, administración y comercialización. Los gastos
# financieros van en un renglón aparte (DesgloseDelPrecio), nunca dentro de este costo.
COMPLETO_INTEGRAL: SistemaDeCosto = _Sistema(
    "completo-integral",
    elementos_del_alcance(Alcance.PRODUCCION)
    | elementos_del_alcance(Alcance.ADMINISTRACION)
    | elementos_del_alcance(Alcance.COMERCIALIZACION),
)
VARIABLE_RESULTANTE: SistemaDeCosto = _Sistema(
    "variable-resultante", elementos_del_alcance(Alcance.VARIABLE)
)
# Vigente (29/11): completo normalizado integral. La normalización (capacidad normal) viene en los
# elementos; este sistema solo suma el alcance integral.
COMPLETO_NORMALIZADO_INTEGRAL: SistemaDeCosto = COMPLETO_INTEGRAL
SISTEMA_VIGENTE: SistemaDeCosto = COMPLETO_NORMALIZADO_INTEGRAL


@dataclass(frozen=True, slots=True)
class DesgloseDelPrecio:
    """Dos renglones separados: el costo de producto y los gastos financieros (decisión del dueño,
    07/12/2026). El precio final incluye ambos, pero nunca se mezclan en el costo de producto.

    Si falta cualquiera, el total queda pendiente (None): nunca se suma un cero en su lugar.
    """

    costo_de_producto: Decimal | None
    gastos_financieros: Decimal | None

    @property
    def total(self) -> Decimal | None:
        if self.costo_de_producto is None or self.gastos_financieros is None:
            return None
        return self.costo_de_producto + self.gastos_financieros
