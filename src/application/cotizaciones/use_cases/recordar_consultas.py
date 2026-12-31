# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/recordar_consultas.py
"""Recordatorio interno de las consultas sin marcar (#556): un correo por corrida.

Cada consulta aparece una sola vez, con número, fecha y enlace. Sin datos de la persona y sin
«Responder a».
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from src.application.cotizaciones.dtos.recordatorio import (
    PlazoRecordatorioRequest,
    RecordatoriosResponse,
)
from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.entities import Mensaje, vence_respuesta
from src.domain.cotizaciones.exceptions import ErrorDeEnvio
from src.domain.cotizaciones.ports import CorreoGateway, SeguimientoRepository

log = logging.getLogger("cotizaciones")

ZONA_LOCAL = ZoneInfo("America/Argentina/Buenos_Aires")


class RecordarConsultasUseCase:
    def __init__(
        self,
        repositorio: SeguimientoRepository,
        correo: CorreoGateway | None,
        reloj: RelojGateway,
        destino: str,
        enlace: Callable[[int, datetime], str],
        plazo: PlazoRecordatorioRequest,
    ) -> None:
        self._repo = repositorio
        self._correo = correo
        self._reloj = reloj
        self._destino = destino
        self._enlace = enlace
        self._plazo = plazo

    def execute(self, confirmar: bool) -> RecordatoriosResponse:
        """Un solo correo con las vencidas. Sin `confirmar` (o sin correo) solo cuenta.

        Se anotan recién cuando el correo salió: si falla, van en la corrida siguiente."""
        ahora = self._reloj.ahora()
        vencidas = self._vencidas(ahora)
        lote = vencidas[: self._plazo.tope]
        if not confirmar or self._correo is None or not lote:
            return RecordatoriosResponse(pendientes=len(vencidas))
        try:
            self._correo.enviar(self._mensaje(lote, len(vencidas) - len(lote), ahora))
        except ErrorDeEnvio as exc:
            log.error("falló el recordatorio consultas=%d tipo=%s", len(lote), exc.tipo)
            return RecordatoriosResponse(len(vencidas), fallidos=len(lote))
        for id_, _ in lote:
            self._repo.anotar_recordatorio(id_, ahora)
        log.info("recordatorio enviado consultas=%s", ",".join(str(id_) for id_, _ in lote))
        return RecordatoriosResponse(len(vencidas), enviados=len(lote))

    def _vencidas(self, ahora: datetime) -> list[tuple[int, datetime]]:
        vencidas = []
        for id_, creada in self._repo.sin_recordar():
            local = creada.astimezone(ZONA_LOCAL)
            if local.date() < self._plazo.desde:
                continue
            if vence_respuesta(local, self._plazo.dias_habiles, self._plazo.feriados) <= ahora:
                vencidas.append((id_, local))
        return vencidas

    def _mensaje(self, lote: list[tuple[int, datetime]], resto: int, ahora: datetime) -> Mensaje:
        renglones = "".join(
            f"N.º {id_} · {creada:%d/%m/%Y}\n{self._enlace(id_, ahora)}\n\n" for id_, creada in lote
        )
        siguen = f"Hay {resto} más: van en el próximo recordatorio.\n\n" if resto else ""
        texto = (
            "Estas consultas siguen sin marcar como respondidas. Si ya respondiste alguna, "
            "marcala con su enlace.\n\n"
            f"{renglones}{siguen}Es un correo interno: no lo reenvíes.\n"
        )
        return Mensaje(
            destinatario=self._destino,
            asunto=f"Recordatorio: consultas sin marcar ({len(lote)})",
            texto=texto,
            html="",
            responder_a="",
        )
