"""Modelos de la capa de aplicación: registro persistido, mensaje de correo y resultado."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal

from cotizaciones.domain.atribucion import Atribucion
from cotizaciones.domain.cotizacion import Cotizacion

EstadoMail = Literal["pendiente", "enviado"]
EstadoConfirmacion = Literal["pendiente", "enviada", "fallida", "no_aplica"]
TipoEnvio = Literal["mail", "confirmacion"]


@dataclass(frozen=True, slots=True)
class Registro:
    """Una cotización guardada. `id` es None hasta que el repositorio la persiste."""

    cotizacion: Cotizacion
    clave: str
    creada_en: datetime
    consentimiento_at: datetime
    consentimiento_version: str
    ip_hash: str
    estado_mail: EstadoMail = "pendiente"
    estado_confirmacion: EstadoConfirmacion = "pendiente"
    origen: str = "sin-marcar"
    atribucion: Atribucion = field(default_factory=Atribucion)
    # Monto en ARS sin IVA. None si no hay precio para el pedido (SPEC 09).
    valor_estimado: Decimal | None = None
    id: int | None = None


@dataclass(frozen=True, slots=True)
class Mensaje:
    destinatario: str
    asunto: str
    texto: str
    html: str
    responder_a: str


@dataclass(frozen=True, slots=True)
class Resultado:
    """Qué responder al cliente. `codigo` es el HTTP que usa la capa de API."""

    ok: bool
    codigo: int
    id: int | None = None
    errores: tuple[str, ...] = field(default=())
    # Solo con 429: segundos hasta que la ventana libera un intento de esa IP (para Retry-After).
    retry_after_seg: int | None = None
    # Al guardar: monto estimado en ARS sin IVA, o None si no hay precio (SPEC 09).
    valor_estimado: Decimal | None = None

    @staticmethod
    def silencioso() -> Resultado:
        """Robot detectado: se agradece igual y no se guarda ni envía nada."""
        return Resultado(ok=True, codigo=200)
