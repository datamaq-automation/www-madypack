# SPDX-License-Identifier: AGPL-3.0-or-later
"""SKU propio de la planilla de stock (decisión del dueño: respetar las planillas de Google).

Formato: <modelo 6 dígitos><papel M|B><gramaje 080|100><sufijo de 3 letras>, p. ej. 120819M100SML.
- modelo: la medida (ancho, fuelle, largo) en cm, con dos dígitos cada uno.
- papel: M = kraft marrón, B = kraft blanco.
- gramaje: 080 o 100 g/m². El gramaje forma parte de la identidad del producto.
- sufijo (confirmado por el dueño, 29/11/2026): primera letra S = sin manijas, C = con manijas;
  segunda letra M (fija); tercera letra L = lisa, I = impresa. Variantes: SML, CML, SMI, CMI.
  Otros sufijos no se inventan: un sufijo desconocido es error.

Este módulo solo parsea y valida. No calcula costos ni cambia el catálogo público.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SUFIJOS_CONOCIDOS = frozenset({"SML", "CML", "SMI", "CMI"})
_PATRON = re.compile(r"^(\d{6})([MB])(080|100)([A-Z]{3})$")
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
