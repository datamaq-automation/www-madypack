# SPDX-License-Identifier: AGPL-3.0-or-later
"""DTOs de la capa de aplicación: resultado de una operación de cotizaciones.

El registro guardado, el mensaje de correo y los tipos de estado viven en el dominio
(`domain/cotizaciones/entities.py`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from domain.cotizaciones.entities import CanalEntrada, EstadoComercial
from domain.cotizaciones.value_objects import DesgloseIva

CANALES_ENTRADA: tuple[CanalEntrada, ...] = ("formulario", "correo", "asistente")
ESTADOS_COMERCIALES: tuple[EstadoComercial, ...] = (
    "nueva",
    "contactada",
    "cotizada",
    "ganada",
    "perdida",
)


@dataclass(frozen=True, slots=True)
class CotizacionResponse:
    """Qué responder al cliente. `codigo` es el HTTP que usa la capa de API."""

    ok: bool
    codigo: int
    id: int | None = None
    errores: tuple[str, ...] = field(default=())
    # Solo con 429: segundos hasta que la ventana libera un intento de esa IP (para Retry-After).
    retry_after_seg: int | None = None
    # Al guardar: monto estimado en ARS sin IVA, o None si no hay precio (SPEC 09).
    valor_estimado: Decimal | None = None
    # Neto, alícuota, IVA y total por separado (decisión del 29/11). No se guarda: se recalcula.
    desglose: DesgloseIva | None = None

    @staticmethod
    def silencioso() -> CotizacionResponse:
        """Robot detectado: se agradece igual y no se guarda ni envía nada."""
        return CotizacionResponse(ok=True, codigo=200)
