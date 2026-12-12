# SPDX-License-Identifier: AGPL-3.0-or-later
"""Modelos de la capa de aplicación: registro persistido, mensaje de correo y resultado."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal

from domain.cotizaciones.atribucion import Atribucion
from domain.cotizaciones.cotizacion import Cotizacion
from domain.cotizaciones.value_objects import DesgloseIva

EstadoMail = Literal["pendiente", "enviado"]
EstadoConfirmacion = Literal["pendiente", "enviada", "fallida", "no_aplica"]
TipoEnvio = Literal["mail", "confirmacion"]
# Seguimiento comercial del lead (ISO 9001 8.2 y 9.1.2). Es independiente de `estado_mail`, que
# solo dice si el aviso interno salió. Toda cotización nace «nueva».
EstadoComercial = Literal["nueva", "contactada", "cotizada", "ganada", "perdida"]
# Por dónde entró la consulta (SPEC 20). Es otro eje que `canal_de` (atribución: google_ads, meta…).
# Las filas anteriores a la columna son del formulario, el único canal que existía.
CanalEntrada = Literal["formulario", "correo", "asistente"]
CANALES_ENTRADA: tuple[CanalEntrada, ...] = ("formulario", "correo", "asistente")
ESTADOS_COMERCIALES: tuple[EstadoComercial, ...] = (
    "nueva",
    "contactada",
    "cotizada",
    "ganada",
    "perdida",
)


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
    # Versión de la lista de precios usada para el valor. Interna (ISO 9001: trazabilidad).
    version_precios: str = ""
    estado_comercial: EstadoComercial = "nueva"
    # Primera vez que alguien de MadyPack respondió al cliente. None mientras nadie respondió.
    primera_respuesta_en: datetime | None = None
    canal_entrada: CanalEntrada = "formulario"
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
    # Neto, alícuota, IVA y total por separado (decisión del 29/11). No se guarda: se recalcula.
    desglose: DesgloseIva | None = None

    @staticmethod
    def silencioso() -> Resultado:
        """Robot detectado: se agradece igual y no se guarda ni envía nada."""
        return Resultado(ok=True, codigo=200)
