# SPDX-License-Identifier: AGPL-3.0-or-later
"""Políticas de margen (estrategias intercambiables). El margen se aplica sobre el costo completo.

- MargenFijo: valor fijo cargado por el dueño. Sin valor, pendiente (None), nunca inventado.
- MargenDinamico: margen base más ajustes de variables, acotado por piso y techo. Cada
  variable es una clase aparte: declara el dato que necesita y devuelve un ajuste en fracción
  de margen. Si falta un dato o un parámetro, el margen queda pendiente. Fuera de la banda, se
  recorta y se informa.

Variables internas sin cablear (solo estructura, sin números): utilización de la planta frente a
la capacidad normal, rotación del stock, variación del costo del papel y tipo de bolsa. La
competencia entra por el puerto ReferenciaDeMercado (siguiente PR), también como ajuste acotado.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class MargenCalculado:
    valor: Decimal | None  # None = pendiente
    recortado: bool  # True si la suma estaba fuera de la banda y se llevó al piso o al techo
    politica: str


class PoliticaDeMargen(Protocol):
    @property
    def nombre(self) -> str: ...

    def margen(self, datos: Mapping[str, Decimal]) -> MargenCalculado: ...


@dataclass(frozen=True, slots=True)
class MargenFijo:
    """Margen fijo. `valor` es la fracción (0,30 = 30 %). None = pendiente del dueño."""

    valor: Decimal | None
    nombre: str = "margen-fijo"

    def margen(self, datos: Mapping[str, Decimal]) -> MargenCalculado:
        del datos  # el margen fijo no depende de variables
        return MargenCalculado(valor=self.valor, recortado=False, politica=self.nombre)


class Variable(Protocol):
    """Una variable de margen: qué datos necesita y qué ajuste propone (en fracción de margen)."""

    @property
    def nombre(self) -> str: ...

    @property
    def necesita(self) -> frozenset[str]: ...

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None: ...


@dataclass(frozen=True, slots=True)
class AjusteLineal:
    """Base lineal: ajuste = (dato - referencia) * pendiente. Sin parámetros, queda pendiente."""

    dato: str
    referencia: Decimal | None
    pendiente: Decimal | None

    def ajuste_de(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        valor = datos.get(self.dato)
        if valor is None or self.referencia is None or self.pendiente is None:
            return None
        return (valor - self.referencia) * self.pendiente


@dataclass(frozen=True, slots=True)
class UtilizacionPlanta:
    nombre: str = "utilizacion-planta"
    necesita: frozenset[str] = frozenset({"utilizacion"})
    parametros: AjusteLineal = AjusteLineal("utilizacion", None, None)

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        return self.parametros.ajuste_de(datos)


@dataclass(frozen=True, slots=True)
class RotacionStock:
    nombre: str = "rotacion-stock"
    necesita: frozenset[str] = frozenset({"rotacion"})
    parametros: AjusteLineal = AjusteLineal("rotacion", None, None)

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        return self.parametros.ajuste_de(datos)


@dataclass(frozen=True, slots=True)
class VariacionCostoPapel:
    nombre: str = "variacion-costo-papel"
    necesita: frozenset[str] = frozenset({"variacion_papel"})
    parametros: AjusteLineal = AjusteLineal("variacion_papel", None, None)

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        return self.parametros.ajuste_de(datos)


@dataclass(frozen=True, slots=True)
class TipoDeBolsa:
    """Impresión y manijas: un ajuste por tipo, con su valor cargado. Sin valor, pendiente."""

    nombre: str = "tipo-de-bolsa"
    necesita: frozenset[str] = frozenset({"tipo"})
    ajustes_por_tipo: Mapping[str, Decimal] = field(default_factory=dict)

    def ajuste(self, datos: Mapping[str, Decimal]) -> Decimal | None:
        clave = str(datos.get("tipo"))
        return self.ajustes_por_tipo.get(clave)


@dataclass(frozen=True, slots=True)
class MargenDinamico:
    base: Decimal | None
    variables: Sequence[Variable]
    piso: Decimal
    techo: Decimal
    nombre: str = "margen-dinamico"

    def __post_init__(self) -> None:
        if self.piso < 0 or self.techo < self.piso:
            raise ValueError("la banda del margen debe ser 0 <= piso <= techo")

    def margen(self, datos: Mapping[str, Decimal]) -> MargenCalculado:
        if self.base is None:
            return MargenCalculado(valor=None, recortado=False, politica=self.nombre)
        suma = self.base
        for variable in self.variables:
            ajuste = variable.ajuste(datos)
            if ajuste is None:
                return MargenCalculado(valor=None, recortado=False, politica=self.nombre)
            suma += ajuste
        recortado = suma < self.piso or suma > self.techo
        valor = min(max(suma, self.piso), self.techo)
        return MargenCalculado(valor=valor, recortado=recortado, politica=self.nombre)
