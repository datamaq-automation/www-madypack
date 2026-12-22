# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/valores_con_respaldo.py
"""Gateway compuesto de valores vigentes con fuente de respaldo."""

from __future__ import annotations

from datetime import date

from src.domain.precios.ports import FuenteDeValoresGateway


class ConRespaldoGateway:
    """Consulta la fuente principal; si la clave no tiene valor, la de respaldo."""

    def __init__(self, principal: FuenteDeValoresGateway, respaldo: FuenteDeValoresGateway) -> None:
        self._principal = principal
        self._respaldo = respaldo

    def contenido(self, clave: str, fecha: date) -> str | None:
        valor = self._principal.contenido(clave, fecha)
        return valor if valor is not None else self._respaldo.contenido(clave, fecha)


ConRespaldo = ConRespaldoGateway
