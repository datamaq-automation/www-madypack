# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/services.py
"""Servicios del dominio de precios: correspondencia combinación → SKU propio y política de margen.
La política es precio = costo base x (1 + margen), con el puerto de costos. La correspondencia es
una tabla explícita, no derivada.

El modelo de 6 dígitos es opaco por medida (12,5 cm no entra en dos dígitos): va en la tabla.
Verificado contra catalogo/correspondencia_bolsas.json de xubio-api (11 medidas, sin diferencias).
El sufijo sale de la combinación: C con manija o S sin, M fija, I con logo o L sin.
El gramaje: el observado (51 combinaciones, GRAMAJE_FIJADO); el resto, 100 g por decisión del dueño
(29/11/2026: es donde la máquina está optimizada). El 80 g es un producto aparte, fuera del sitio.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from src.domain.compartido.value_objects import Combinacion
from src.domain.precios.value_objects import GRAMAJE_FIJADO

GRAMAJE_POR_DEFECTO = 100  # decisión del dueño (29/11/2026), no un dato medido

MODELO_POR_MEDIDA: dict[str, str] = {
    "12,5 x 8 x 19 cm": "120819",
    "12,5 x 8 x 26 cm": "120826",
    "12,5 x 8 x 40 cm": "120840",
    "12,5 x 8 x 41 cm": "120841",
    "16 x 10 x 24 cm": "161024",
    "22 x 10 x 30 cm": "221030",
    "22 x 10 x 41 cm": "221041",
    "26 x 12 x 36 cm": "261236",
    "28 x 16 x 38 cm": "281638",
    "30 x 12 x 32 cm": "301232",
    "30 x 12 x 41 cm": "301241",
}
PAPEL_A_LETRA: dict[str, str] = {"Kraft marrón": "M", "Kraft blanco": "B"}


def gramaje_de_combinacion(papel: str, medida: str, manija: str, logo: str) -> int:
    """Gramaje observado si lo hay; si no, el por defecto del dueño."""
    return GRAMAJE_FIJADO.get((papel, medida, manija, logo), GRAMAJE_POR_DEFECTO)


def sku_de_combinacion(*, papel: str, medida: str, manija: str, logo: str) -> str:
    """SKU de la combinación. Un dato desconocido es error, no se adivina."""
    if medida not in MODELO_POR_MEDIDA:
        raise ValueError(f"medida sin modelo asignado: {medida!r}")
    if papel not in PAPEL_A_LETRA:
        raise ValueError(f"papel desconocido: {papel!r}")
    if manija not in ("Con manija", "Sin manija") or logo not in ("Con logo", "Sin logo"):
        raise ValueError("manija o logo desconocido")
    gramaje = gramaje_de_combinacion(papel, medida, manija, logo)
    sufijo = ("C" if manija == "Con manija" else "S") + "M" + ("I" if logo == "Con logo" else "L")
    return f"{MODELO_POR_MEDIDA[medida]}{PAPEL_A_LETRA[papel]}{gramaje:03d}{sufijo}"


ESCALA_DEL_PRECIO = Decimal("0.01")
BASES_DEL_MARGEN = ("variable", "completo")
BASE_POR_DEFECTO = "completo"


def precio_con_margen(costo_base: Decimal, margen: Decimal) -> Decimal:
    """Precio = costo base x (1 + margen). La base la elige el llamador (`base_margen`)."""
    if costo_base <= 0:
        raise ValueError("el costo base debe ser positivo")
    if margen < 0:
        raise ValueError("el margen no puede ser negativo")
    return (costo_base * (1 + margen)).quantize(ESCALA_DEL_PRECIO, rounding=ROUND_HALF_UP)


def precio_de_centavos(precio: Decimal) -> bool:
    """R11: un precio utilizable es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(ESCALA_DEL_PRECIO)


def precio_valido(precio: Decimal, costo_base: Decimal) -> bool:
    """R11: además de `precio_de_centavos`, el precio no queda debajo del costo base redondeado
    a centavos (piso de contribución: el margen nunca es negativo)."""
    piso = costo_base.quantize(ESCALA_DEL_PRECIO, rounding=ROUND_HALF_UP)
    return precio_de_centavos(precio) and precio >= piso


class CostoDeLaCombinacion(Protocol):
    """Puerto: de dónde salen los costos de una bolsa (lo implementa el costeo)."""

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo variable por bolsa buena en una tirada de `bolsas`, o None si no se puede."""
        ...

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo completo (variable + mano de obra fija absorbida) por bolsa buena, o None."""
        ...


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
