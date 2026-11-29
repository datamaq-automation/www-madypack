"""SKU propio de la planilla de stock (decisión del dueño: respetar las planillas de Google).

Formato: <modelo 6 dígitos><papel M|B><gramaje 080|100><sufijo de 3 letras>, p. ej. 120819M100SML.
- modelo: la medida (ancho, fuelle, largo) en cm, con dos dígitos cada uno.
- papel: M = kraft marrón, B = kraft blanco.
- gramaje: 080 o 100 g/m². El gramaje forma parte de la identidad del producto.
- sufijo: SML = sin manijas, lisa. Otros sufijos no se inventan: un sufijo desconocido es error.

Este módulo solo parsea y valida. No calcula costos ni cambia el catálogo público.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATRON = re.compile(r"^(\d{6})([MB])(080|100)(SML)$")
SUFIJOS_CONOCIDOS = frozenset({"SML"})
PAPELES = {"M": "Kraft marrón", "B": "Kraft blanco"}


class SkuInvalido(ValueError):
    """El código no tiene el formato del SKU propio, o tiene un sufijo que no conocemos."""


@dataclass(frozen=True, slots=True)
class Sku:
    codigo: str
    modelo: str
    papel: str
    gramaje: int
    sufijo: str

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
