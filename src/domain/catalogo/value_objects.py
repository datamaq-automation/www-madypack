# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del catálogo: medida, cantidad, combinación, formato de bolsa y opciones.

Las opciones son la fuente de verdad del backend. Una combinación válida es la clave para buscar
un precio (papel + manija + medida + logo). El frontend (index.html) repite estas listas: si
cambian, hay que actualizar el HTML.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

ANCHOS_MM: tuple[int, ...] = (125, 160, 220, 260, 280, 300)


FUELLE_MINIMO_MM = 80


FUELLE_MAXIMO_MM = 180


CUTOFF_MAXIMO_CM = Decimal(53)


GRAMAJES: tuple[int, ...] = (80, 100)


COLORES: tuple[str, ...] = ("marron", "blanco")


SOLAPA_MINIMA_CM = Decimal(2)


SOLAPA_MAXIMA_CM = Decimal(4)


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
    """Una medida del catálogo, en el texto que muestra el formulario (ancho x fuelle x largo)."""

    texto: str

    def __post_init__(self) -> None:
        # Compatibilidad: un texto anterior (p. ej. de una cotización guardada) se lleva al actual.
        if self.texto in TEXTOS_ANTERIORES:
            object.__setattr__(self, "texto", TEXTOS_ANTERIORES[self.texto])
        if self.texto not in MEDIDAS:
            raise ValueError(f"medida fuera de catálogo: {self.texto!r}")


@dataclass(frozen=True, slots=True)
class Cantidad:
    """Unidades de una línea. Cero es válido; negativas o por encima del tope, no."""

    unidades: int

    def __post_init__(self) -> None:
        if not 0 <= self.unidades <= CANTIDAD_MAXIMA:
            raise ValueError(f"cantidad fuera de rango: {self.unidades}")


@dataclass(frozen=True, slots=True)
class Combinacion:
    """Una bolsa del catálogo: papel, manija, medida y logo, todos dentro de sus opciones."""

    papel: str
    manija: str
    medida: Medida
    logo: str

    def __post_init__(self) -> None:
        _exigir("papel", self.papel, PAPELES)
        _exigir("manija", self.manija, MANIJAS)
        _exigir("logo", self.logo, LOGOS)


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


MEDIDAS: Final[tuple[str, ...]] = (
    "12,5 x 8 x 19 cm",
    "12,5 x 8 x 26 cm",
    "12,5 x 8 x 40 cm",
    "12,5 x 8 x 41 cm",
    "16 x 10 x 24 cm",
    "22 x 10 x 30 cm",
    "22 x 10 x 41 cm",
    "26 x 12 x 36 cm",
    "28 x 16 x 38 cm",
    "30 x 12 x 32 cm",
    "30 x 12 x 41 cm",
)


# Textos anteriores de las medidas «12» (nominal 12 cm). Se aceptan al leer cotizaciones guardadas y
# en el cálculo; nunca se muestran ni se aceptan como opción nueva. Decisión del dueño, 29/11/2026.
TEXTOS_ANTERIORES: Final[dict[str, str]] = {
    "12 x 8 x 19 cm": "12,5 x 8 x 19 cm",
    "12 x 8 x 26 cm": "12,5 x 8 x 26 cm",
    "12 x 8 x 41 cm": "12,5 x 8 x 41 cm",
}


MANIJAS: Final[tuple[str, ...]] = ("Con manija", "Sin manija")


PAPELES: Final[tuple[str, ...]] = ("Kraft marrón", "Kraft blanco")


LOGOS: Final[tuple[str, ...]] = ("Sin logo", "Con logo")


MAX_BOLSAS: Final[int] = 10


# Mínimo de venta sobre el total del pedido. Es informativo: el frontend avisa y no bloquea el
# envío, así que la validación no lo exige.
CANTIDAD_MINIMA: Final[int] = 1000


# Tope por línea del pedido: descarta valores absurdos.
CANTIDAD_MAXIMA: Final[int] = 10_000_000
