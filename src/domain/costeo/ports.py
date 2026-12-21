# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/costeo/ports.py
"""Puertos del costeo: fuentes de datos y parámetros que implementa la infraestructura."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from src.domain.costeo.value_objects import (
    CapacidadNormal,
    ElementosDelCosto,
    ProduccionMensual,
    RenglonDeGasto,
    Ruta,
    ValorVigente,
)


class CapacidadNormalRepository(Protocol):
    nombre: str

    def capacidad(
        self, historia: Sequence[ProduccionMensual], hoy: date
    ) -> CapacidadNormal | None: ...


class ProduccionHistoricaRepository(Protocol):
    def meses(self) -> list[ProduccionMensual]:
        """Historia completa disponible. Lista vacía si no hay datos cargados."""
        ...


class GastosRepository(Protocol):
    def renglones(self, desde: date, hasta: date) -> list[RenglonDeGasto]:
        """Renglones del período (ambos extremos incluidos). Lista vacía si no hay datos."""
        ...


class GastosFinancierosRepository(Protocol):
    def importe_mensual(self, desde: date, hasta: date) -> Decimal | None:
        """Promedio mensual de gastos financieros del período. None = pendiente (sin dato)."""
        ...


class ParametrosCosteoRepository(Protocol):
    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        """Precio de un kilo de papel del color dado."""
        ...

    def calidad(self, bolsas: int) -> Decimal:
        """Q de una tirada de `bolsas` buenas: fracción de papel que termina en bolsas buenas.

        Va de 0 (excluido) a 1 y depende de la tirada: las chicas pierden más papel.
        """
        ...

    def solapa_cm(self) -> Decimal:
        """Solapa por defecto para presupuestar (2 a 4 cm)."""
        ...

    def ancho_maximo_de_bobina_cm(self) -> Decimal:
        """Ancho de bobina máximo que admite la máquina."""
        ...


class ParametrosManoObraRepository(Protocol):
    """Parámetros de una máquina para la mano de obra por bolsa (SPEC 11, OEE)."""

    def costo_hora_variable(self, maquina: str) -> Decimal:
        """Costo de la hora de operación que varía con la producción (la electricidad no entra)."""
        ...

    def costo_hora_fijo(self, maquina: str) -> Decimal:
        """Costo de la hora de operación que no varía con la producción."""
        ...

    def velocidad_ideal_por_hora(self, maquina: str) -> Decimal:
        """Bolsas por hora a toda máquina."""
        ...

    def disponibilidad(self, maquina: str) -> Decimal:
        """A: tiempo que produce sobre el planificado, entre 0 (excluido) y 1."""
        ...

    def performance(self, maquina: str) -> Decimal:
        """P: velocidad real sobre la ideal, entre 0 (excluido) y 1."""
        ...

    def horas_de_preparacion(self, maquina: str) -> Decimal:
        """Horas de preparación de una tirada (cambio de medida o papel)."""
        ...


class ParametrosPegamentoRepository(Protocol):
    """Pegamento por aplicación (SPEC 11): solapa y fondo; la manija se modela aparte."""

    def cobertura_g_m2(self, aplicacion: str) -> Decimal:
        """Gramos de pegamento por m² de la zona encolada (a medir; hoy es una hipótesis)."""
        ...

    def precio_del_kilo_de_pegamento(self, aplicacion: str) -> Decimal:
        """Precio de un kilo del pegamento de esa aplicación."""
        ...


class ParametrosCosteadorRepository(
    ParametrosCosteoRepository,
    ParametrosManoObraRepository,
    ParametrosPegamentoRepository,
    Protocol,
):
    """Todo lo que necesita el Costeador; un adaptador de configuración lo implementa entero."""


class ParametrosCombinacionRepository(Protocol):
    """Lo que el catálogo no dice y la producción debe dar para costear una combinación."""

    def gramaje(self, papel: str) -> int:
        """Gramaje (g/m²) del papel del catálogo ("Kraft marrón", "Kraft blanco")."""
        ...

    def maquina(self) -> str:
        """Máquina confeccionadora con la que se costea el catálogo."""
        ...

    def costo_manija_por_bolsa(self) -> Decimal | None:
        """Costo variable de la manija por bolsa; None si todavía no está cargado."""
        ...

    def costo_logo_por_bolsa(self) -> Decimal | None:
        """Costo variable de imprimir el logo por bolsa; None si todavía no está cargado."""
        ...


class SistemaCostoRepository(Protocol):
    @property
    def nombre(self) -> str: ...

    @property
    def alcance(self) -> frozenset[str]: ...

    def costo(self, elementos: ElementosDelCosto) -> Decimal | None: ...


class ValoresRepository(Protocol):
    def vigente(self, clave: str, fecha: date) -> ValorVigente | None:
        """El valor vigente de la clave en esa fecha, o None si no hay (pendiente)."""
        ...

    def registrar(
        self,
        clave: str,
        contenido: str,
        desde: date,
        registrado_por: str,
        registrado_en: datetime,
    ) -> ValorVigente:
        """Guarda un valor nuevo y cierra el anterior. Lanza ValorNoAplicable si viola la
        vigencia."""
        ...

    def historial(self, clave: str) -> list[ValorVigente]:
        """Todos los valores de la clave, del más viejo al más nuevo. Nunca se borran."""
        ...


class RepositorioDeRutasLectura(Protocol):
    """Lo que necesita el cálculo de rutas: la ruta y el costo de cada etapa."""

    def ruta_vigente(self, nombre: str, fecha: date) -> Ruta | None: ...

    def costo_etapa_vigente(self, etapa: str, fecha: date) -> Decimal | None: ...
