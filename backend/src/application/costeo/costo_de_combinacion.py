# SPDX-License-Identifier: AGPL-3.0-or-later
"""Costo variable por bolsa de una combinación del catálogo (SPEC 11, SPEC 12).

Traduce la combinación a un formato de máquina y le suma la manija y el logo. Devuelve None cuando
la combinación no se puede costear hoy (formato fuera de máquina o un costo todavía sin cargar):
nunca inventa un valor.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal

from domain.catalogo.formato import FormatoBolsa
from domain.catalogo.value_objects import Combinacion
from domain.costeo.costeador import Costeador, CostoPorBolsa
from domain.costeo.parametros import ParametrosDeCombinacion

_MEDIDA = re.compile(r"^(\d+(?:,\d+)?) x (\d+) x (\d+) cm$")
# Ancho real de la bolsa en mm, por medida del catálogo. Tabla explícita: el ancho no se deriva
# del texto. Las tres medidas «12» son 12,5 cm en la hoja «medidas y pesos» (29/11/2026): nominales
# 12 en el catálogo, y el texto público no cambia. El fuelle y el alto siguen saliendo del texto.
_ANCHO_REAL_MM: dict[str, int] = {
    "12,5 x 8 x 19 cm": 125,
    "12,5 x 8 x 26 cm": 125,
    "12,5 x 8 x 40 cm": 125,
    "12,5 x 8 x 41 cm": 125,
    "16 x 10 x 24 cm": 160,
    "22 x 10 x 30 cm": 220,
    "22 x 10 x 41 cm": 220,
    "26 x 12 x 36 cm": 260,
    "28 x 16 x 38 cm": 280,
    "30 x 12 x 32 cm": 300,
    "30 x 12 x 41 cm": 300,
}
_ANCHO_DE_MAQUINA_MM = {120: 125}
_COLOR_DE_PAPEL = {"Kraft marrón": "marron", "Kraft blanco": "blanco"}
CON_MANIJA = "Con manija"
CON_LOGO = "Con logo"


def formato_de_combinacion(combinacion: Combinacion, gramaje: int) -> FormatoBolsa:
    """Formato de máquina de una combinación. La medida del catálogo es ancho x fuelle x largo."""
    texto = combinacion.medida.texto
    partes = _MEDIDA.match(texto)
    if partes is None or texto not in _ANCHO_REAL_MM:
        raise ValueError(f"medida sin formato de máquina: {texto!r}")
    fuelle, alto = int(partes.group(2)) * 10, int(partes.group(3)) * 10
    return FormatoBolsa.desde_mm(
        _ANCHO_REAL_MM[texto],
        alto,
        fuelle,
        gramaje,
        _COLOR_DE_PAPEL[combinacion.papel],
    )


class CostoDeCombinacion:
    def __init__(self, costeador: Costeador, parametros: ParametrosDeCombinacion) -> None:
        self._costeador = costeador
        self._p = parametros

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo variable de una bolsa buena en una tirada de `bolsas`, o None si no se puede.
        Dato informativo (piso de contribución): no define el precio por defecto."""
        return self._costo(combinacion, bolsas, lambda c: c.costo_variable)

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        """Costo completo (variable + mano de obra fija absorbida) por bolsa buena, o None.
        Es la base del margen con `base_margen: completo` (decisión del dueño, 23/11/2026)."""
        return self._costo(combinacion, bolsas, lambda c: c.costo_estandar)

    def _costo(
        self, combinacion: Combinacion, bolsas: int, elegir: Callable[[CostoPorBolsa], Decimal]
    ) -> Decimal | None:
        extras = self._extras(combinacion)
        if extras is None:
            return None
        formato = formato_de_combinacion(combinacion, self._p.gramaje(combinacion.papel))
        try:
            costo = self._costeador.costear(formato, self._p.maquina(), bolsas)
        except ValueError:
            return None
        return elegir(costo) + extras

    def _extras(self, combinacion: Combinacion) -> Decimal | None:
        total = Decimal(0)
        if combinacion.manija == CON_MANIJA:
            manija = self._p.costo_manija_por_bolsa()
            if manija is None:
                return None
            total += manija
        if combinacion.logo == CON_LOGO:
            logo = self._p.costo_logo_por_bolsa()
            if logo is None:
                return None
            total += logo
        return total
