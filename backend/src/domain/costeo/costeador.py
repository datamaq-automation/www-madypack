# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicio de dominio Costeador (SPEC 11): costo variable y estándar de una bolsa buena.

Costo variable (marginal, piso de precio) = papel + pegamento + mano de obra variable.
Costo estándar (informativo, no define el precio) = costo variable + mano de obra fija absorbida.

Redondeo: los cálculos internos son `Decimal` sin redondear; el dinero se redondea una sola
vez, al armar el resultado, a `ESCALA_DEL_DINERO` decimales (por bolsa), mitad hacia arriba.
Los totales del resultado se calculan sobre los montos sin redondear.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from domain.catalogo.services import ancho_de_bobina_cm, motivos_de_rechazo
from domain.catalogo.value_objects import FormatoBolsa
from domain.costeo.mano_de_obra import (
    mano_de_obra_fija_absorbida,
    mano_de_obra_variable,
)
from domain.costeo.papel import costo_papel
from domain.costeo.repositories import ParametrosDelCosteador
from domain.costeo.services import costo_pegamento

ESCALA_DEL_DINERO = Decimal("0.0001")


def redondear_dinero(monto: Decimal) -> Decimal:
    return monto.quantize(ESCALA_DEL_DINERO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class CostoPorBolsa:
    """Costo de una bolsa buena, por componente, ya redondeado."""

    papel: Decimal
    pegamento: Decimal
    mano_de_obra_variable: Decimal
    costo_variable: Decimal
    mano_de_obra_fija_absorbida: Decimal
    costo_estandar: Decimal


class Costeador:
    def __init__(self, parametros: ParametrosDelCosteador) -> None:
        self._p = parametros

    def costear(self, formato: FormatoBolsa, maquina: str, bolsas: int) -> CostoPorBolsa:
        motivos = motivos_de_rechazo(formato)
        if motivos:
            raise ValueError("formato no presupuestable: " + "; ".join(motivos))
        solapa = self._p.solapa_cm()
        bobina = ancho_de_bobina_cm(formato, solapa)
        if bobina > self._p.ancho_maximo_de_bobina_cm():
            raise ValueError(f"ancho de bobina {bobina} cm supera el máximo de la máquina")
        papel = costo_papel(formato, self._p, bolsas, bobina)
        pegamento = costo_pegamento(formato, solapa, self._p)
        variable_mo = mano_de_obra_variable(maquina, bolsas, self._p, self._p)
        fija = mano_de_obra_fija_absorbida(maquina, bolsas, self._p, self._p)
        variable = papel + pegamento + variable_mo
        return CostoPorBolsa(
            papel=redondear_dinero(papel),
            pegamento=redondear_dinero(pegamento),
            mano_de_obra_variable=redondear_dinero(variable_mo),
            costo_variable=redondear_dinero(variable),
            mano_de_obra_fija_absorbida=redondear_dinero(fija),
            costo_estandar=redondear_dinero(variable + fija),
        )
