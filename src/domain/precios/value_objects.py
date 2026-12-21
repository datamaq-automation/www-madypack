# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/value_objects.py
"""Objetos de valor del dominio de precios: lectura de Xubio, SKU propio, lista de SKU de stock,
gramaje fijado y variable de competencia.

Movido desde productos.py, stock.py, sku.py, skus_stock.py, gramaje_fijado.py y
variable_competencia.py (#586); sin cambios de comportamiento.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from src.domain.precios.entities import Clave, ReferenciaDeMercado
from src.domain.precios.exceptions import SkuInvalido


@dataclass(frozen=True, slots=True)
class Producto:
    codigo: str
    nombre: str | None
    unidad_medida: str | None
    categoria: str | None
    tasa_iva: str | None  # porcentaje tal como lo declara la fuente
    activo: bool | None
    productoid: int | None  # id de la réplica (productoid); no se inventa


@dataclass(frozen=True, slots=True)
class SaldoStock:
    nombre: str
    stock: Decimal | None
    activo: bool | None


SUFIJOS_CONOCIDOS = frozenset({"SML", "CML", "SMI", "CMI"})
_PATRON = re.compile(r"^(\d{6})([MB])(080|100)([A-Z]{3})$")
PAPELES = {"M": "Kraft marrón", "B": "Kraft blanco"}


@dataclass(frozen=True, slots=True)
class Sku:
    codigo: str
    modelo: str
    papel: str
    gramaje: int
    sufijo: str

    @property
    def con_manijas(self) -> bool:
        return self.sufijo[0] == "C"

    @property
    def impresa(self) -> bool:
        return self.sufijo[2] == "I"

    @classmethod
    def desde_codigo(cls, codigo: str) -> Sku:
        m = _PATRON.match(codigo)
        if m is None:
            raise SkuInvalido(f"código de SKU con formato inesperado: {codigo!r}")
        modelo, papel, gramaje, sufijo = m.groups()
        if sufijo not in SUFIJOS_CONOCIDOS:
            raise SkuInvalido(f"sufijo no conocido en {codigo!r}")
        return cls(
            codigo=codigo, modelo=modelo, papel=PAPELES[papel], gramaje=int(gramaje), sufijo=sufijo
        )


SKUS_STOCK: tuple[str, ...] = (
    "120819B080SML",
    "120819M100SML",
    "120826B080SML",
    "120826M100SML",
    "120841B080SML",
    "120841M100SML",
    "161024M100SML",
    "221020M100SML",
    "221030B100SML",
    "221030M100SML",
    "221041B100SML",
    "221041M100SML",
    "221230M100SML",
    "221241M100SML",
    "261236B100SML",
    "261236M100SML",
    "261241M100SML",
    "281236M100SML",
    "281241M080SML",
    "281638B100SML",
    "281638M080SML",
    "281638M100SML",
    "301232B100SML",
    "301232M100SML",
    "301241B100SML",
    "301241M080SML",
    "301241M100SML",
    "301643M100SML",
)


GRAMAJE_FIJADO: dict[tuple[str, str, str, str], int] = {
    ("Kraft marrón", "12,5 x 8 x 19 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 19 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 26 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 26 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 41 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 41 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "16 x 10 x 24 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "22 x 10 x 30 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "22 x 10 x 30 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "22 x 10 x 41 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "26 x 12 x 36 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "26 x 12 x 36 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "28 x 16 x 38 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "28 x 16 x 38 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "30 x 12 x 32 cm", "Con manija", "Sin logo"): 100,
    ("Kraft marrón", "30 x 12 x 32 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "30 x 12 x 41 cm", "Con manija", "Con logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 19 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 26 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 41 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "16 x 10 x 24 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "16 x 10 x 24 cm", "Sin manija", "Con logo"): 100,
    ("Kraft marrón", "22 x 10 x 30 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "22 x 10 x 30 cm", "Sin manija", "Con logo"): 100,
    ("Kraft marrón", "22 x 10 x 41 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "26 x 12 x 36 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft marrón", "26 x 12 x 36 cm", "Sin manija", "Con logo"): 100,
    ("Kraft marrón", "30 x 12 x 32 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "12,5 x 8 x 19 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "12,5 x 8 x 26 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "12,5 x 8 x 41 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "16 x 10 x 24 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "22 x 10 x 30 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "22 x 10 x 30 cm", "Con manija", "Con logo"): 100,
    ("Kraft blanco", "22 x 10 x 41 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "26 x 12 x 36 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "26 x 12 x 36 cm", "Con manija", "Con logo"): 100,
    ("Kraft blanco", "30 x 12 x 32 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "30 x 12 x 41 cm", "Con manija", "Sin logo"): 100,
    ("Kraft blanco", "12,5 x 8 x 26 cm", "Sin manija", "Sin logo"): 80,
    ("Kraft blanco", "12,5 x 8 x 41 cm", "Sin manija", "Sin logo"): 80,
    ("Kraft blanco", "22 x 10 x 30 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "22 x 10 x 30 cm", "Sin manija", "Con logo"): 100,
    ("Kraft blanco", "22 x 10 x 41 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "26 x 12 x 36 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "26 x 12 x 36 cm", "Sin manija", "Con logo"): 100,
    ("Kraft blanco", "28 x 16 x 38 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "30 x 12 x 32 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "30 x 12 x 41 cm", "Sin manija", "Sin logo"): 100,
    ("Kraft blanco", "30 x 12 x 41 cm", "Sin manija", "Con logo"): 100,
    ("Kraft marrón", "12,5 x 8 x 40 cm", "Sin manija", "Sin logo"): 100,
}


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


MARGEN_MINIMO = Decimal("0")
MARGEN_MAXIMO = Decimal(
    "0.30"
)  # rango del margen de ganancia (sobre costo completo), según el dueño


@dataclass(frozen=True, slots=True)
class ParametrosDeMargen:
    """Margen fijo con piso y techo, y decimales del redondeo. Vienen del repositorio de valores."""

    margen: Decimal
    piso: Decimal
    techo: Decimal
    decimales: int = 2

    def __post_init__(self) -> None:
        for nombre, valor in (("margen", self.margen), ("piso", self.piso), ("techo", self.techo)):
            if not (MARGEN_MINIMO <= valor <= MARGEN_MAXIMO):
                raise ValueError(
                    f"el {nombre} de ganancia debe estar entre 0 % y 30 % (recibido {valor})"
                )
        if not (self.piso <= self.techo):
            raise ValueError("el piso no puede superar al techo del margen")
        if self.decimales < 0:
            raise ValueError("los decimales del redondeo no pueden ser negativos")

    @property
    def margen_aplicado(self) -> Decimal:
        return min(max(self.margen, self.piso), self.techo)


def precio_neto(costo: Decimal, parametros: ParametrosDeMargen) -> Decimal:
    """Precio neto sin IVA: costo por (1 + margen acotado), redondeado a los decimales."""
    bruto = costo * (Decimal(1) + parametros.margen_aplicado)
    return bruto.quantize(Decimal(1).scaleb(-parametros.decimales), rounding=ROUND_HALF_UP)


def con_iva(neto: Decimal, alicuota: Decimal) -> Decimal:
    """Precio para presentar con IVA. Solo presentación: el neto es el que se guarda."""
    return (neto * (Decimal(1) + alicuota)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def precio_con_piso_de_contribucion(precio: Decimal, costo_variable: Decimal) -> Decimal:
    """Protección técnica: el precio no queda por debajo del costo variable."""
    return max(precio, costo_variable)


def precio_de_sku(
    costo: Decimal | None,
    parametros: ParametrosDeMargen | None,
    costo_variable: Decimal | None = None,
) -> Decimal | None:
    """Precio neto del SKU. Sin costo o sin margen cargado, pendiente (None): nunca cero.

    Con costo variable, el piso de contribución aplica (el precio no baja de ese costo).
    Sin costo variable, el piso espera ese dato.
    """
    if costo is None or parametros is None:
        return None
    neto = precio_neto(costo, parametros)
    if costo_variable is None:
        return neto
    return precio_con_piso_de_contribucion(neto, costo_variable)
