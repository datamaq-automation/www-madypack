# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/costeo/value_objects.py
"""Objetos de valor del costeo: datos inmutables, enumeraciones y constantes."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


@dataclass(frozen=True, slots=True)
class CapacidadNormal:
    bolsas_por_mes: Decimal
    criterio: str  # nombre de la política que la calculó, p. ej. "promedio-movil-12"
    version: str  # huella de la historia y de la política; ver version_capacidad

    def __post_init__(self) -> None:
        if self.bolsas_por_mes <= 0:
            raise ValueError("la capacidad normal debe ser positiva")
        if not self.criterio or not self.version:
            raise ValueError("la capacidad normal necesita criterio y versión")


@dataclass(frozen=True, slots=True)
class ProduccionMensual:
    mes: str  # "AAAA-MM"
    bolsas: Decimal

    def __post_init__(self) -> None:
        if len(self.mes) != 7 or self.mes[4] != "-" or not self.mes.replace("-", "").isdigit():
            raise ValueError(f"mes con formato inválido: {self.mes!r}")
        if self.bolsas < 0:
            raise ValueError("la producción no puede ser negativa")


ESCALA_DEL_DINERO = Decimal("0.0001")


@dataclass(frozen=True, slots=True)
class CostoInsumo:
    codigo: str
    ultimo_costo_unitario: Decimal | None
    fecha_ultimo: date | None
    costo_promedio_ponderado: Decimal | None
    cantidad_total: Decimal | None
    comprobantes: int | None
    fuente: str


@dataclass(frozen=True, slots=True)
class CostoCompras:
    simulado: bool
    moneda: str | None
    insumos: tuple[CostoInsumo, ...]
    excepciones: tuple[
        tuple[str, str], ...
    ]  # (comprobante, motivo): facturas sin detalle, sin costo

    def costo_de(self, codigo: str) -> CostoInsumo | None:
        return next((i for i in self.insumos if i.codigo == codigo), None)

    def mapa_insumo_a_sku(self) -> None:
        """Pendiente: el mapa insumo → código de producto lo define el catálogo de Xubio (#373)."""
        return None


CENTAVO = Decimal("0.01")


class GrupoDeCosto(Enum):
    MANO_DE_OBRA = "mano_de_obra"
    ELECTRICIDAD = "electricidad"
    ADMINISTRATIVOS = "administrativos"


class CentroDeCosto(Enum):
    PRODUCCION = "produccion"
    ADMINISTRACION = "administracion"


@dataclass(frozen=True, slots=True)
class RenglonDeGasto:
    """Un renglón de asiento: cuenta, centro, y el importe con signo (DEBE suma, HABER resta)."""

    periodo: date
    cuenta_codigo: str
    centro: CentroDeCosto | None
    importe: Decimal  # con signo: DEBE positivo, HABER negativo


class ElementoDelCosto(Enum):
    INDIRECTOS_DE_PRODUCCION = "indirectos_de_produccion"
    ADMINISTRACION = "administracion"


@dataclass(frozen=True, slots=True)
class GastoMensualPromedio:
    """Promedio mensual de un grupo, calculado sobre 12 meses del balance. None = falta el dato."""

    grupo: GrupoDeCosto
    importe: Decimal | None
    centro: CentroDeCosto | None


_CM2_POR_M2 = Decimal(10_000)

_G_POR_KG = Decimal(1_000)

SOLAPA = "solapa"

FONDO = "fondo"


@dataclass(frozen=True, slots=True)
class CapacidadDeRuta:
    bolsas_por_mes: Decimal
    cuello_de_botella: str  # nombre de la etapa que limita el ritmo
    versiones: tuple[str, ...]  # versiones de la capacidad de cada etapa, para trazabilidad


class TipoEtapa(Enum):
    PROPIA = "propia"
    EXTERNA = "externa"


@dataclass(frozen=True, slots=True)
class Etapa:
    nombre: str
    tipo: TipoEtapa
    elemento: str  # elemento del costo que absorbe, p. ej. "tercerizacion" o "cuerdas_y_manijas"
    deposito_salida: str | None = None  # p. ej. "bolsas_lisas"; None si no es un depósito de salida

    def __post_init__(self) -> None:
        if not self.nombre.strip():
            raise ValueError("la etapa necesita un nombre")


@dataclass(frozen=True, slots=True)
class Ruta:
    nombre: str
    etapas: tuple[Etapa, ...]
    manijas: bool
    impresion: bool
    delivery: bool

    def __post_init__(self) -> None:
        if not self.etapas:
            raise ValueError("una ruta necesita al menos una etapa")
        nombres = [e.nombre for e in self.etapas]
        if len(set(nombres)) != len(nombres):
            raise ValueError(f"la ruta {self.nombre} repite una etapa")


@dataclass(frozen=True, slots=True)
class RegistroTirada:
    periodo: str  # AAAA-MM
    fecha: date
    medida: str
    papel: str
    cantidad_buena: int
    cantidad_mala: int
    kilos_papel: Decimal
    kilos_buenos: Decimal
    kilos_malos: Decimal


@dataclass(slots=True)
class InformeDeCalidad:
    leidas: int = 0
    aceptadas: int = 0
    rechazos: Counter[str] = field(default_factory=Counter[str])

    @property
    def rechazadas(self) -> int:
        return sum(self.rechazos.values())

    def meses_cubiertos(self, registros: list[RegistroTirada]) -> int:
        return len({r.periodo for r in registros})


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


@dataclass(frozen=True, slots=True)
class ValorVigente:
    clave: str
    contenido: str  # número o texto, como texto: el dominio lo interpreta
    desde: date
    hasta: date | None  # None = vigente hoy
    registrado_por: str
    registrado_en: datetime

    def vigente_en(self, fecha: date) -> bool:
        return self.desde <= fecha and (self.hasta is None or fecha < self.hasta)


CERO = Decimal("0")
