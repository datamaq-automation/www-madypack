# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/csp/use_cases/registrar_informes.py
"""Cuenta los informes de la CSP con un tope por minuto y por proceso (#50)."""

from __future__ import annotations

from datetime import datetime

from src.domain.compartido.ports import RelojGateway
from src.domain.csp.ports import ConteosCspRepository
from src.domain.csp.services import violaciones_de

PEDIDOS_POR_MINUTO = 120


class RegistrarInformesUseCase:
    def __init__(self, repositorio: ConteosCspRepository, reloj: RelojGateway) -> None:
        self._repo = repositorio
        self._reloj = reloj
        self._minuto: datetime | None = None
        self._usados = 0

    def admitir(self) -> bool:
        """False cuando ya entraron todos los pedidos de este minuto."""
        minuto = self._reloj.ahora().replace(second=0, microsecond=0)
        if minuto != self._minuto:
            self._minuto, self._usados = minuto, 0
        self._usados += 1
        return self._usados <= PEDIDOS_POR_MINUTO

    def execute(self, datos: object) -> None:
        violaciones = violaciones_de(datos)
        if violaciones:
            self._repo.sumar(self._reloj.ahora().date(), violaciones)
