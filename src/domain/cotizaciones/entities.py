# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/cotizaciones/entities.py
"""Entidades de cotizaciones: cotización, líneas, seguimiento y bandeja de salida."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Final, Literal

from src.domain.compartido.value_objects import Cantidad, Catalogo, Combinacion
from src.domain.cotizaciones.exceptions import ConflictoDeCuerpo

BASE_SEGUNDOS = 60

TOPE_SEGUNDOS = 6 * 3600

INTENTOS_MAXIMOS = 8


class Estado(Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    FALLIDO = "fallido"  # agotados los intentos: requiere atención


@dataclass(frozen=True, slots=True)
class Entrada:
    clave_externa: str
    tipo: str  # p. ej. "presupuesto" o "cliente"
    huella: str
    cuerpo: dict[str, Any] | None  # None una vez confirmada (se purga)
    estado: Estado
    intentos: int
    proximo: datetime
    creada_en: datetime
    ultimo_error: str = ""  # tipo de error, sin datos
    referencia_externa: str | None = None
    alerta: bool = False


@dataclass(frozen=True, slots=True)
class LineaBolsa:
    papel: str
    manija: str
    medida: str
    logo: str
    cantidad: int


@dataclass(frozen=True, slots=True)
class Seguimiento:
    """Lo que el export necesita del seguimiento de una cotización. Sin datos personales."""

    estado: str
    creada_en: datetime
    primera_respuesta_en: datetime | None = None


@dataclass(frozen=True, slots=True)
class LineaPedido:
    """Una línea del pedido: qué bolsa y cuántas unidades."""

    combinacion: Combinacion
    cantidad: Cantidad


@dataclass(frozen=True, slots=True)
class Cotizacion:
    nombre: str
    empresa: str
    email: str
    celular: str
    bolsas: tuple[LineaBolsa, ...]
    comentarios: str
    acepta_promociones: bool

    @property
    def total(self) -> int:
        return sum(linea.cantidad for linea in self.bolsas)

    def lineas_pedido(self, catalogo: Catalogo) -> tuple[LineaPedido, ...]:
        """Las bolsas como líneas del catálogo. Lanza ValueError si una bolsa no tiene todas sus
        opciones: el formulario las deja optativas, y una combinación incompleta no tiene precio."""
        return tuple(
            LineaPedido(
                catalogo.combinacion(linea.papel, linea.manija, linea.medida, linea.logo),
                Cantidad(linea.cantidad),
            )
            for linea in self.bolsas
        )

    def contenido(self) -> dict[str, object]:
        """Campos normalizados, en orden estable. Sirve para huellas y para plantillas."""
        return {
            "nombre": self.nombre,
            "empresa": self.empresa,
            "email": self.email,
            "celular": self.celular,
            "bolsas": [
                {
                    "papel": linea.papel,
                    "manija": linea.manija,
                    "medida": linea.medida,
                    "logo": linea.logo,
                    "cantidad": linea.cantidad,
                }
                for linea in self.bolsas
            ],
            "comentarios": self.comentarios,
            "acepta_promociones": self.acepta_promociones,
        }


def huella_del_cuerpo(cuerpo: dict[str, Any]) -> str:
    """Huella estable del cuerpo (claves ordenadas): sirve para la idempotencia."""
    serializado = json.dumps(cuerpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def proximo_intento(ahora: datetime, intentos: int) -> datetime:
    """Retroceso exponencial: 60 s, 120 s, 240 s… con tope de 6 horas."""
    segundos = min(BASE_SEGUNDOS * (2 ** max(intentos - 1, 0)), TOPE_SEGUNDOS)
    return ahora + timedelta(seconds=segundos)


def encolar(
    existentes: dict[str, Entrada],
    clave_externa: str,
    tipo: str,
    cuerpo: dict[str, Any],
    ahora: datetime,
) -> tuple[dict[str, Entrada], Entrada]:
    """Agrega una entrada, o devuelve la existente si el cuerpo es el mismo (si no, conflicto)."""
    huella = huella_del_cuerpo(cuerpo)
    if clave_externa in existentes:
        previa = existentes[clave_externa]
        if previa.huella != huella:
            raise ConflictoDeCuerpo(f"la clave {clave_externa} ya existe con otro cuerpo")
        return existentes, previa
    nueva = Entrada(
        clave_externa=clave_externa,
        tipo=tipo,
        huella=huella,
        cuerpo=cuerpo,
        estado=Estado.PENDIENTE,
        intentos=0,
        proximo=ahora,
        creada_en=ahora,
    )
    return {**existentes, clave_externa: nueva}, nueva


def a_enviar(existentes: dict[str, Entrada], ahora: datetime, limite: int) -> list[Entrada]:
    """Entradas pendientes cuyo próximo intento ya llegó, más antiguas primero."""
    listas = [e for e in existentes.values() if e.estado is Estado.PENDIENTE and e.proximo <= ahora]
    return sorted(listas, key=lambda e: (e.proximo, e.creada_en))[:limite]


def registrar_fallo(entrada: Entrada, ahora: datetime, tipo_error: str) -> Entrada:
    """Un intento fallido: reprograma con retroceso, o pasa a fallido con alerta al agotarlos."""
    intentos = entrada.intentos + 1
    if intentos >= INTENTOS_MAXIMOS:
        return replace(
            entrada,
            intentos=intentos,
            estado=Estado.FALLIDO,
            ultimo_error=tipo_error,
            alerta=True,
        )
    return replace(
        entrada,
        intentos=intentos,
        proximo=proximo_intento(ahora, intentos),
        ultimo_error=tipo_error,
    )


def confirmar(entrada: Entrada, referencia_externa: str) -> Entrada:
    """Xubio confirmó: se purga el cuerpo y queda solo la referencia."""
    if not referencia_externa:
        raise ValueError("la confirmación necesita la referencia externa")
    return replace(
        entrada,
        estado=Estado.CONFIRMADO,
        cuerpo=None,
        referencia_externa=referencia_externa,
        ultimo_error="",
        alerta=False,
    )


def clave_de_limite(ip: str) -> str:
    texto = (ip or "").strip()
    try:
        direccion = ipaddress.ip_address(texto)
    except ValueError:
        return ip
    if direccion.version == 6:
        if direccion.ipv4_mapped is not None:
            return str(direccion.ipv4_mapped)
        return str(ipaddress.ip_network(f"{direccion}/64", strict=False))
    return str(direccion)


@dataclass(frozen=True, slots=True)
class Atribucion:
    fuente: str = ""
    medio: str = ""
    campana: str = ""
    pagina_entrada: str = ""
    gclid: str = ""


EstadoMail = Literal["pendiente", "enviado"]
EstadoConfirmacion = Literal["pendiente", "enviada", "fallida", "no_aplica"]
TipoEnvio = Literal["mail", "confirmacion"]
# Seguimiento comercial del lead (ISO 9001 8.2 y 9.1.2). Es independiente de `estado_mail`, que
# solo dice si el aviso interno salió. Toda cotización nace «nueva».
EstadoComercial = Literal["nueva", "contactada", "cotizada", "ganada", "perdida"]
# Por dónde entró la consulta (SPEC 20). Es otro eje que `canal_de` (atribución: google_ads, meta…).
# Las filas anteriores a la columna son del formulario, el único canal que existía.
# «anuncio» es el formulario de un anuncio de Google. «otro» es solo de lectura: un canal que esta
# versión no conoce (por ejemplo, tras volver a una versión anterior).
CanalEntrada = Literal["formulario", "correo", "asistente", "anuncio", "otro"]
CANAL_FORMULARIO: CanalEntrada = "formulario"
CANAL_DESCONOCIDO: CanalEntrada = "otro"
CorreoAlCliente = Literal["confirmacion", "whatsapp", "ninguno"]


def correo_al_cliente(canal: CanalEntrada) -> CorreoAlCliente:
    """Qué correo le corresponde a la persona, si está habilitado. Ninguno a quien escribió desde un
    anuncio (no dejó sus datos en el sitio) ni a un canal que esta versión no conoce."""
    if canal == "correo":
        return "whatsapp"
    return "confirmacion" if canal in ("formulario", "asistente") else "ninguno"


def es_consulta(canal: CanalEntrada, bolsas: int) -> bool:
    """Si es una consulta sin pedido, que no lleva precio ni detalle de bolsas. Un canal desconocido
    se decide por lo que trae."""
    return canal in ("correo", "anuncio") or (canal == CANAL_DESCONOCIDO and bolsas == 0)


@dataclass(frozen=True, slots=True)
class Mensaje:
    destinatario: str
    asunto: str
    texto: str
    html: str
    responder_a: str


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
class Cliente:
    """Datos mínimos del solicitante para darlo de alta o buscarlo en Xubio."""

    nombre: str
    identificacion: str


@dataclass(frozen=True, slots=True)
class LineaDePresupuesto:
    """Un ítem del presupuesto a emitir en Xubio."""

    codigo: str
    cantidad: int
    precio_neto: Decimal


@dataclass(frozen=True, slots=True)
class Presupuesto:
    """Presupuesto a registrar en Xubio (sin cablear al formulario todavía)."""

    referencia: str
    cliente_id: str
    lineas: tuple[LineaDePresupuesto, ...]


# Enlace firmado para marcar «Ya respondí» (#556): solo permite marcar esa consulta.
PLAZO_ENLACE: Final = timedelta(days=14)


@dataclass(frozen=True, slots=True)
class FirmaRespondida:
    secreto: str = field(repr=False)

    def consulta(self, id_: str, vence: str, firma: str, ahora: datetime) -> int | None:
        """El número de la consulta, o None si el enlace no vale o venció."""
        if not (_es_numero(id_) and _es_numero(vence)):
            return None
        if not hmac.compare_digest(self._firmar(id_, vence).encode(), firma.encode()):
            return None
        return int(id_) if ahora.timestamp() <= int(vence) else None

    def ruta(self, id_: int, ahora: datetime) -> str:
        vence = str(int((ahora + PLAZO_ENLACE).timestamp()))
        return f"/api/consultas/{id_}/respondida?v={vence}&f={self._firmar(str(id_), vence)}"

    def _firmar(self, id_: str, vence: str) -> str:
        mensaje = f"respondida|{id_}|{vence}".encode()
        return hmac.new(self.secreto.encode(), mensaje, hashlib.sha256).hexdigest()


def _es_numero(texto: str) -> bool:
    return texto.isascii() and texto.isdigit() and len(texto) <= 12


def vence_respuesta(creada: datetime, dias_habiles: int, feriados: frozenset[date]) -> datetime:
    """La misma hora, `dias_habiles` después, sin contar fines de semana ni feriados (#556)."""
    momento, faltan = creada, dias_habiles
    while faltan:
        momento += timedelta(days=1)
        if momento.weekday() < 5 and momento.date() not in feriados:
            faltan -= 1
    return momento
