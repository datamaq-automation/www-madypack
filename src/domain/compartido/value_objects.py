# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/compartido/value_objects.py
"""Objetos de valor del catálogo: medida, cantidad, combinación, formato de bolsa y opciones.

Las opciones y los límites están en data/catalogo.yaml y llegan como `Catalogo`, que crea y valida
medidas y combinaciones. Una combinación válida es la clave para buscar un precio (papel + manija +
medida + logo).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

_MM_POR_CM = Decimal(10)


@dataclass(frozen=True, slots=True)
class FormatoBolsa:
    """Ancho, alto y fuelle en cm; gramaje en g/m²; color del papel. No valida por sí solo."""

    ancho_cm: Decimal
    alto_cm: Decimal
    fuelle_cm: Decimal
    gramaje: int
    color: str

    @classmethod
    def desde_mm(
        cls, ancho_mm: int, alto_mm: int, fuelle_mm: int, gramaje: int, color: str
    ) -> FormatoBolsa:
        return cls(
            Decimal(ancho_mm) / _MM_POR_CM,
            Decimal(alto_mm) / _MM_POR_CM,
            Decimal(fuelle_mm) / _MM_POR_CM,
            gramaje,
            color,
        )


@dataclass(frozen=True, slots=True)
class Medida:
    """Una medida, en el texto que muestra el formulario (ancho x fuelle x largo).
    La crea `Catalogo.medida`, que la valida."""

    texto: str


@dataclass(frozen=True, slots=True)
class Cantidad:
    """Unidades de una línea. Cero es válido; negativas o por encima del tope, no."""

    unidades: int

    def __post_init__(self) -> None:
        if not 0 <= self.unidades <= CANTIDAD_MAXIMA:
            raise ValueError(f"cantidad fuera de rango: {self.unidades}")


@dataclass(frozen=True, slots=True)
class Combinacion:
    """Una bolsa: papel, manija, medida y logo. La crea `Catalogo.combinacion`, que la valida."""

    papel: str
    manija: str
    medida: Medida
    logo: str


@dataclass(frozen=True, slots=True)
class LimitesMaquina:
    """Lo que puede fabricar la máquina. Anchos y fuelle en mm; cutoff y solapa en cm."""

    anchos_mm: tuple[int, ...]
    fuelle_minimo_mm: int
    fuelle_maximo_mm: int
    cutoff_maximo_cm: Decimal
    gramajes: tuple[int, ...]
    colores: tuple[str, ...]
    solapa_minima_cm: Decimal
    solapa_maxima_cm: Decimal


@dataclass(frozen=True, slots=True)
class Catalogo:
    """Opciones y parámetros del negocio. Los carga un `CatalogoGateway` (data/catalogo.yaml)."""

    medidas: tuple[str, ...]
    # Textos que tuvieron algunas medidas: se aceptan en cotizaciones guardadas, no como opción.
    textos_anteriores: Mapping[str, str]
    papeles: tuple[str, str]
    manijas: tuple[str, str]
    logos: tuple[str, str]
    max_bolsas: int
    # Mínimo de venta sobre el total del pedido.
    cantidad_minima: int
    limites: LimitesMaquina

    def medida(self, texto: str) -> Medida:
        """La medida vigente de ese texto. Un texto anterior se lleva al actual."""
        vigente = self.textos_anteriores.get(texto, texto)
        _exigir("medida", vigente, self.medidas)
        return Medida(vigente)

    def combinacion(self, papel: str, manija: str, medida: str, logo: str) -> Combinacion:
        """Una combinación del catálogo. Lanza ValueError si algún dato no es una opción."""
        _exigir("papel", papel, self.papeles)
        _exigir("manija", manija, self.manijas)
        _exigir("logo", logo, self.logos)
        return Combinacion(papel, manija, self.medida(medida), logo)

    def combinaciones(self) -> Iterator[Combinacion]:
        """Todas las combinaciones del catálogo, en el orden de sus opciones."""
        for papel in self.papeles:
            for manija in self.manijas:
                for medida in self.medidas:
                    for logo in self.logos:
                        yield self.combinacion(papel, manija, medida, logo)


def _exigir(campo: str, valor: str, opciones: tuple[str, ...]) -> None:
    if valor not in opciones:
        raise ValueError(f"{campo} fuera de catálogo: {valor!r}")


# Tope por línea del pedido: descarta valores absurdos.
CANTIDAD_MAXIMA: Final[int] = 10_000_000
