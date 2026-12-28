# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/parametros_combinacion_json.py
"""Adaptador de ParametrosCombinacionRepository: la sección "catalogo" del archivo de parámetros.

Es el mismo archivo que lee `ParametrosJsonGateway`, fuera del repo. Los costos de manija y
logo pueden ser null mientras no estén cargados: esas combinaciones quedan sin costo y sin precio.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


class ParametrosDeCombinacionJsonGateway:
    def __init__(self, datos: dict[str, Any], papeles: tuple[str, ...]) -> None:
        seccion = datos.get("catalogo")
        if not isinstance(seccion, dict):
            raise ValueError("falta la sección 'catalogo'")
        gramajes = seccion.get("gramaje_por_papel")
        if not isinstance(gramajes, dict):
            raise ValueError("falta 'catalogo.gramaje_por_papel'")
        try:
            self._gramajes = {papel: int(gramajes[papel]) for papel in papeles}
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("gramaje_por_papel debe tener un entero por cada papel") from error
        maquina = seccion.get("maquina")
        if not isinstance(maquina, str) or not maquina:
            raise ValueError("falta 'catalogo.maquina'")
        self._maquina = maquina
        self._manija = self._opcional(seccion, "costo_manija_por_bolsa")
        self._logo = self._opcional(seccion, "costo_logo_por_bolsa")

    @staticmethod
    def _opcional(seccion: dict[str, Any], clave: str) -> Decimal | None:
        valor = seccion.get(clave)
        if valor is None or valor == "PENDIENTE":
            return None
        try:
            return Decimal(str(valor))
        except InvalidOperation:
            raise ValueError(f"'catalogo.{clave}' no es un número") from None

    def gramaje(self, papel: str) -> int:
        return self._gramajes[papel]

    def maquina(self) -> str:
        return self._maquina

    def costo_manija_por_bolsa(self) -> Decimal | None:
        return self._manija

    def costo_logo_por_bolsa(self) -> Decimal | None:
        return self._logo
