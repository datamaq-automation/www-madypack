# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/dtos/cotizacion.py
"""DTOs de la capa de aplicación: resultado de una operación de cotizaciones.

El registro guardado, el mensaje de correo y los tipos de estado viven en el dominio
(`domain/cotizaciones/entities.py`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from src.domain.cotizaciones.entities import CanalEntrada, EstadoComercial, correo_al_cliente
from src.domain.cotizaciones.services import ModoCta
from src.domain.cotizaciones.value_objects import DesgloseIva

CANALES_ENTRADA: tuple[CanalEntrada, ...] = (
    "formulario",
    "correo",
    "asistente",
    "anuncio",
    "otro",
)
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


@dataclass(frozen=True, slots=True)
class PoliticaRequest:
    limite_por_hora: int
    tiempo_minimo_ms: int
    ventana_idempotencia_seg: int
    mail_habilitado: bool
    mail_confirmacion: bool
    destino: str
    respuestas: str
    consentimiento_version: str
    origen: str = "sin-marcar"
    limite_por_hora_sin_verificacion: int = 2
    alicuota_iva: Decimal | None = None
    entrega_whatsapp_por_correo: bool = False
    modo_cta: ModoCta = ModoCta.DIRECTO
    enlace_respondida: Callable[[int, datetime], str] | None = None

    def confirma_al_cliente(self, canal: CanalEntrada) -> bool:
        """Si el correo que le corresponde a la persona, según el canal, está habilitado."""
        habilitados = {
            "whatsapp": self.entrega_whatsapp_por_correo,
            "confirmacion": self.mail_confirmacion,
        }
        return habilitados.get(correo_al_cliente(canal), False)


@dataclass(frozen=True, slots=True)
class RegistrarCotizacionRequest:
    datos: Mapping[str, str]
    ip: str
    tiempo_relleno_ms: int
    clave_idempotencia: str | None = None
    exige_tiempo: bool = False
    token_verificacion: str = ""
    canal_entrada: CanalEntrada = "formulario"


@dataclass(frozen=True, slots=True)
class ReenvioResponse:
    confirmado: bool
    pendientes_mail: int
    pendientes_confirmacion: int
    enviados: int = 0
    fallidos: int = 0
    omitidos: int = 0


Politica = PoliticaRequest
Entrada = RegistrarCotizacionRequest
Resumen = ReenvioResponse
