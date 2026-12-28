# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/clics_whatsapp.py
"""Clics al botón de WhatsApp (SPEC 20): un conteo por día y canal de atribución.

Un clic no es una consulta: no crea filas en `cotizaciones` ni guarda IP, hash ni contenido. Si
el conteo falla, la redirección a WhatsApp sigue igual: medir nunca le cierra el canal al cliente.
"""

from __future__ import annotations

import logging

from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.ports import CotizacionesRepository
from src.domain.cotizaciones.services import canal_de

log = logging.getLogger("cotizaciones")
# Los parámetros vienen de la URL: se recortan antes de clasificarlos.
_LARGO_MAXIMO = 200


class ContarClicWhatsappUseCase:
    def __init__(self, repositorio: CotizacionesRepository, reloj: RelojGateway) -> None:
        self._repo = repositorio
        self._reloj = reloj

    def execute(self, fuente: str, medio: str, gclid: str) -> str:
        """Cuenta el clic y devuelve su canal. Nunca lanza."""
        canal = canal_de(fuente[:_LARGO_MAXIMO], medio[:_LARGO_MAXIMO], gclid[:_LARGO_MAXIMO])
        try:
            self._repo.contar_clic_whatsapp(canal, self._reloj.ahora())
        except Exception as exc:
            log.warning("no se pudo contar el clic a WhatsApp: %s", type(exc).__name__)
        return canal
