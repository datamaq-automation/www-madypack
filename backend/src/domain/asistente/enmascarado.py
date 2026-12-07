# SPDX-License-Identifier: AGPL-3.0-or-later
"""Enmascarado de datos de contacto en texto libre (SPEC 20, R5).

Los mensajes que el asistente no entendió se guardan para mejorar las reglas, pero sin datos de
contacto: antes de guardarlos, los correos y los teléfonos que el cliente haya escrito se
reemplazan por un marcador. Las medidas («22 x 10 x 30») y las cantidades no se tocan. El
asistente analiza el texto ya enmascarado: un teléfono nunca se lee como cantidad.
"""

from __future__ import annotations

import re
from typing import Final

MARCA_CORREO: Final = "<correo>"
MARCA_TELEFONO: Final = "<telefono>"
_CORREO: Final = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
# Ocho o más dígitos, con espacios, guiones o paréntesis en el medio y un «+» opcional. El punto
# no separa: «10.000.000» es una cantidad, no un teléfono.
_TELEFONO: Final = re.compile(r"\+?\(?\d(?:[\s()-]*\d){7,}")


def enmascarar(texto: str) -> str:
    return _TELEFONO.sub(MARCA_TELEFONO, _CORREO.sub(MARCA_CORREO, texto))
