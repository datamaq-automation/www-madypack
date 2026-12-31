# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/marcar_respondida.py
"""Caso de uso: marcar una consulta como respondida desde el enlace firmado del correo."""

from __future__ import annotations

import logging

from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.entities import FirmaRespondida
from src.domain.cotizaciones.ports import SeguimientoRepository

log = logging.getLogger("cotizaciones")


class MarcarRespondidaUseCase:
    def __init__(
        self, repositorio: SeguimientoRepository, firma: FirmaRespondida, reloj: RelojGateway
    ) -> None:
        self._repo = repositorio
        self._firma = firma
        self._reloj = reloj

    def consulta(self, id_: str, vence: str, firma: str) -> int | None:
        """None sin distinguir por qué: enlace inválido, vencido o consulta que no existe."""
        numero = self._firma.consulta(id_, vence, firma, self._reloj.ahora())
        return numero if numero is not None and self._repo.existe(numero) else None

    def execute(self, id_: str, vence: str, firma: str) -> bool:
        numero = self.consulta(id_, vence, firma)
        if numero is None:
            return False
        if self._repo.marcar_contestada(numero, self._reloj.ahora()):
            # La hora la pone el registro. Sin IP ni datos de la consulta.
            log.info("consulta marcada como respondida por enlace id=%d", numero)
        return True
