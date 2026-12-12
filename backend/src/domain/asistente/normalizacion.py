# SPDX-License-Identifier: AGPL-3.0-or-later
"""Normalización del texto del cliente (SPEC 20, etapa 2).

Pasos, en orden: recorte de largo, minúsculas, sin tildes (la «ñ» queda como «n»), medidas
reemplazadas por un marcador, signos fuera y números (con dígitos o con letras) leídos como
cantidades. Determinista: misma entrada, mismo resultado.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Final

from domain.asistente.medidas import PATRON_MEDIDA, MedidaEscrita, leer_medida
from domain.asistente.services import leer_numero

LARGO_MAXIMO: Final = 500
MARCADOR_MEDIDA: Final = "<medida>"
# «1.000» y «2.500.000» son miles (convención argentina); «1,5» es decimal.
_MILES: Final = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_DECIMAL: Final = re.compile(r"^\d+(?:,\d+)?$")
_SIGNOS: Final = re.compile(r"[^\w<>,.\s]|(?<!\d)[,.]|[,.](?!\d)")
_K_PEGADA: Final = re.compile(r"(?<=\d)k\b")
_FACTORES: Final[dict[str, int]] = {
    "mil": 1000,
    "k": 1000,
    "millon": 1_000_000,
    "millones": 1_000_000,
}
_SIGNO_POR: Final = "\u00d7"


@dataclass(frozen=True, slots=True)
class TextoNormalizado:
    """`palabras` lleva las medidas como MARCADOR_MEDIDA, en el mismo orden que `medidas`."""

    original: str
    palabras: tuple[str, ...]
    medidas: tuple[MedidaEscrita, ...]
    cantidades: tuple[int, ...]


def sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def normalizar(texto: str) -> TextoNormalizado:
    recortado = texto[:LARGO_MAXIMO]
    base = _K_PEGADA.sub(" k", sin_tildes(recortado.lower()).replace(_SIGNO_POR, " x "))
    medidas = tuple(leer_medida(m) for m in PATRON_MEDIDA.finditer(base))
    con_marcador = PATRON_MEDIDA.sub(f" {MARCADOR_MEDIDA} ", base)
    palabras = tuple(_SIGNOS.sub(" ", con_marcador).split())
    return TextoNormalizado(recortado, palabras, medidas, tuple(_cantidades(palabras)))


def _cantidades(palabras: tuple[str, ...]) -> list[int]:
    """Enteros positivos del texto, fuera de las medidas: «500», «1.000», «2 mil», «1,5 mil»,
    «quinientas», «dos mil quinientas». Un decimal sin multiplicador no es una cantidad."""
    encontradas: list[int] = []
    i = 0
    while i < len(palabras):
        valor, consumidas = numero_en(palabras, i)
        if valor is not None and valor > 0:
            encontradas.append(valor)
        i += max(consumidas, 1)
    return encontradas


def numero_en(palabras: tuple[str, ...], i: int) -> tuple[int | None, int]:
    """(entero o None, palabras consumidas) del número que empieza en `i`."""
    leido = leer_numero(palabras, i)
    if leido is not None:
        return leido
    base = _digitos(palabras[i])
    if base is None:
        return None, 1
    siguiente = palabras[i + 1] if i + 1 < len(palabras) else ""
    if siguiente in _FACTORES:
        return _entero(base * _FACTORES[siguiente]), 2
    return _entero(base), 1


def _digitos(palabra: str) -> Decimal | None:
    if _MILES.match(palabra):
        return Decimal(palabra.replace(".", ""))
    if _DECIMAL.match(palabra):
        try:
            return Decimal(palabra.replace(",", "."))
        except InvalidOperation:  # pragma: no cover - el patrón ya lo garantiza
            return None
    return None


def _entero(valor: Decimal) -> int | None:
    return int(valor) if valor == valor.to_integral_value() else None
