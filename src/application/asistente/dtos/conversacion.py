# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/dtos/conversacion.py
"""DTOs de la capa de aplicación del asistente conversacional."""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Respuesta


@dataclass(frozen=True, slots=True)
class TurnoResponse:
    id: str
    respuesta: Respuesta
    estado: str
    sigue: bool = False  # al cerrar no se arranca otra conversación: la sigue el mismo motor
    pasos: tuple[str, ...] = ()  # solo en el recorrido que califica
    previa: Conversacion | None = None  # como estaba antes del mensaje, para poder deshacerlo


@dataclass(frozen=True, slots=True)
class CotizacionExternaResponse:
    ok: bool
    codigo: int = 200
    id: int | None = None
    errores: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RegistrarLeadResponse:
    estado_http: int
    turno: TurnoResponse | None = None
    errores: tuple[str, ...] = ()
    cotizacion_id: int | None = None
    resumen_pedido: str = ""


@dataclass(frozen=True, slots=True)
class DecisionBotResponse:
    """Qué hizo el Agent Bot con un mensaje y por qué. El motivo va al log y a los contadores."""

    respondio: bool
    motivo: str
    reintentar: bool = False  # no se atendió: conviene que Chatwoot lo reenvíe
    pasos: tuple[str, ...] = ()  # los que cumplió la respuesta publicada, para contarlos


Turno = TurnoResponse
ResultadoCotizacionExterna = CotizacionExternaResponse
ResultadoLead = RegistrarLeadResponse
