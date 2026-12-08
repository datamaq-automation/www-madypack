# SPDX-License-Identifier: AGPL-3.0-or-later
"""Medidas escritas por el cliente: «30x40», «30 x 40 cm», «30 por 40», «12,5 x 8 x 19 cm».

Devuelve las dimensiones en el orden escrito, en centímetros. Cuál es el ancho, el fuelle o el
alto, y a qué medida del catálogo corresponde, lo decide el léxico (no esta función).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

_NUMERO: Final = r"\d+(?:,\d+)?"
_UNIDAD: Final = r"(?:\s*(?P<u{n}>cm|mm|centimetros?|milimetros?)\b)?"
_SEPARADOR: Final = r"\s*(?:x|por|\*)\s*"
PATRON_MEDIDA: Final = re.compile(
    rf"(?<![\d,])(?P<a>{_NUMERO}){_UNIDAD.format(n=1)}{_SEPARADOR}"
    rf"(?P<b>{_NUMERO}){_UNIDAD.format(n=2)}"
    rf"(?:{_SEPARADOR}(?P<c>{_NUMERO}){_UNIDAD.format(n=3)})?"
    r"(?![\d,])"
)


@dataclass(frozen=True, slots=True)
class MedidaEscrita:
    """Dimensiones en centímetros, en el orden en que las escribió el cliente."""

    dimensiones: tuple[Decimal, ...]

    def texto(self) -> str:
        return " x ".join(_formato(d) for d in self.dimensiones) + " cm"


def leer_medida(coincidencia: re.Match[str]) -> MedidaEscrita:
    """Convierte una coincidencia de PATRON_MEDIDA. Si alguna dimensión dice «mm», todas se
    toman en milímetros (nadie escribe «300 mm x 40 cm»)."""
    unidades = {coincidencia.group(f"u{n}") or "" for n in (1, 2, 3)}
    en_mm = any(u.startswith("m") for u in unidades)
    valores = [coincidencia.group(g) for g in ("a", "b", "c") if coincidencia.group(g)]
    dimensiones = tuple(_decimal(v) / (10 if en_mm else 1) for v in valores)
    return MedidaEscrita(tuple(d.normalize() for d in dimensiones))


def _decimal(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


def _formato(valor: Decimal) -> str:
    entero = valor == valor.to_integral_value()
    return str(int(valor)) if entero else format(valor, "f").replace(".", ",")
