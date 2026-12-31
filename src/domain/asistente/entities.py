# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/entities.py
"""Entidades del asistente: la conversación y el paso de diálogo que la produce."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from typing import Any, Final

from src.domain.asistente.value_objects import (
    _NO,
    _PREGUNTAS_FRECUENTES,
    _SI,
    _SI_NO,
    ESTADOS,
    FALLOS_PARA_DERIVAR,
    REQUERIDOS,
    Respuesta,
    Slots,
    TextoNormalizado,
    opciones,
)
from src.domain.compartido.value_objects import Catalogo


def la_atiende_una_persona(estado: str | None, tipo_asignado: str | None) -> bool:
    """La conversación de Chatwoot tiene una persona asignada y no volvió al bot (pendiente).
    Con la conversación pendiente, el asignado suele ser el propio Agent Bot (`AgentBot`)."""
    return tipo_asignado == "User" and estado != "pending"


@dataclass(frozen=True, slots=True)
class Conversacion:
    estado: str = "saludo"
    slots: Slots = field(default_factory=Slots)
    fallos: int = 0
    precio: Decimal | None = None
    motivo_derivacion: str | None = None
    # Mensajes recibidos: el caso de uso corta la conversación al llegar al máximo.
    mensajes: int = 0


@dataclass(frozen=True, slots=True)
class Paso:
    conversacion: Conversacion
    respuesta: Respuesta


def responder(
    conv: Conversacion,
    texto: TextoNormalizado,
    nuevos: Slots,
    intencion: str,
    catalogo: Catalogo,
) -> Paso:
    """Un mensaje del cliente, ya analizado (texto, slots e intención)."""
    if conv.estado in ("cierre", "derivada", "precio"):
        return Paso(conv, Respuesta(f"estado_{conv.estado}"))
    if intencion == "persona":
        return _derivar(conv, "pedido_del_cliente")
    if conv.estado == "contacto":
        return contacto_recibido(conv)
    if intencion in _PREGUNTAS_FRECUENTES and nuevos.vacio():
        return Paso(conv, contestar(conv, "pregunta_frecuente", catalogo, intencion))
    if conv.estado == "confirmacion" and nuevos.vacio():
        return _confirmacion(conv, set(texto.palabras), catalogo)
    return _pedido(conv, nuevos, catalogo)


def contestar(
    conv: Conversacion, clave: str, catalogo: Catalogo, dato: str | None = None
) -> Respuesta:
    """Respuesta a otra pregunta, con la del pedido que quedó pendiente y sus opciones."""
    pendiente = _pregunta_pendiente(conv, catalogo)
    return Respuesta(clave, pendiente.opciones if pendiente else (), dato, pendiente)


def _pregunta_pendiente(conv: Conversacion, catalogo: Catalogo) -> Respuesta | None:
    if conv.estado == "confirmacion":
        return Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots))
    if conv.estado != "pedido":
        return None
    for campo in REQUERIDOS:
        if getattr(conv.slots, campo) is None:
            return Respuesta(f"preguntar_{campo}", opciones(catalogo)[campo])
    return Respuesta("que_cambiar", REQUERIDOS)


def texto_de_respuesta(respuesta: Respuesta, textos: Mapping[str, str]) -> str:
    """Texto de la respuesta y, debajo, el de la pregunta pendiente. Las opciones que el texto no
    nombra van bajo la pregunta que las ofrece: sin botones, el texto es lo único que se ve."""
    formulario = Respuesta("formulario") if respuesta.formulario else None
    presentes = [r for r in (respuesta, formulario, respuesta.pendiente) if r is not None]
    partes = [textos.get(r.clave, "").replace("{dato}", r.dato or "") for r in presentes]
    lista = _opciones_sin_nombrar(respuesta.opciones, "\n".join(partes))
    quien = len(partes) - 1 if respuesta.pendiente is not None else 0
    if lista and partes[quien]:  # sin pregunta no hay qué contestar
        partes[quien] = f"{partes[quien]}\n{lista}"
    return "\n".join(p for p in partes if p)


def _opciones_sin_nombrar(ofrecidas: tuple[str, ...], texto: str) -> str:
    """La lista, si falta nombrar alguna. Una pregunta de sí o no ya dice cómo contestarla."""
    if not ofrecidas or ofrecidas == _SI_NO:
        return ""
    nombradas = all(re.search(rf"\b{re.escape(o)}\b", texto, re.IGNORECASE) for o in ofrecidas)
    return "" if nombradas else " · ".join(ofrecidas)


def con_precio(conv: Conversacion, precio: Decimal | None) -> Paso:
    """Resultado del motor de precios para el pedido confirmado. None: sin precio, deriva."""
    if conv.estado != "precio":
        raise ValueError(f"el precio llega en el estado «precio», no en «{conv.estado}»")
    # R11: el motor no entrega un precio utilizable (nulo, no finito, no positivo): se deriva.
    if precio is None or not precio.is_finite() or precio <= 0:
        return _derivar(conv, "sin_precio")
    siguiente = replace(conv, estado="cierre", precio=precio)
    return Paso(siguiente, Respuesta("precio", dato=str(precio)))


def contacto_recibido(conv: Conversacion) -> Paso:
    if conv.estado == "derivada":
        return Paso(replace(conv, estado="cierre"), Respuesta("cierre"))
    if conv.estado == "contacto":
        return Paso(replace(conv, estado="precio"), Respuesta("calculando_precio"))
    raise ValueError(f"no se piden datos de contacto en el estado «{conv.estado}»")


def _pedido(conv: Conversacion, nuevos: Slots, catalogo: Catalogo) -> Paso:
    slots = _combinar(conv.slots, nuevos)
    if nuevos.vacio() and conv.estado == "saludo":
        return Paso(replace(conv, estado="pedido"), Respuesta("saludo"))
    if nuevos.vacio():
        return _sin_avance(conv, catalogo)
    conv = replace(conv, estado="pedido", slots=slots, fallos=0)
    if slots.medida_fuera_de_catalogo is not None:
        return _derivar(conv, "fuera_de_catalogo")
    if nuevos.conflictos:
        campo = nuevos.conflictos[0]
        ofrece = "medida" if campo == "medida_fuera_de_catalogo" else campo
        return Paso(conv, Respuesta(f"aclarar_{campo}", opciones(catalogo).get(ofrece, ())))
    if slots.cantidad is not None and slots.cantidad < catalogo.cantidad_minima:
        return _derivar(conv, "bajo_el_minimo")
    return _siguiente_pregunta(conv, catalogo)


def _siguiente_pregunta(conv: Conversacion, catalogo: Catalogo) -> Paso:
    for campo in REQUERIDOS:
        if getattr(conv.slots, campo) is None:
            return Paso(conv, Respuesta(f"preguntar_{campo}", opciones(catalogo)[campo]))
    confirmar = replace(conv, estado="confirmacion")
    return Paso(confirmar, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))


def _sin_avance(conv: Conversacion, catalogo: Catalogo) -> Paso:
    fallos = conv.fallos + 1
    if fallos >= FALLOS_PARA_DERIVAR:
        return _derivar(replace(conv, fallos=fallos), "no_entiende")
    conv = replace(conv, fallos=fallos)
    if conv.estado == "confirmacion":
        return Paso(conv, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))
    pendiente = next((c for c in REQUERIDOS if getattr(conv.slots, c) is None), "cantidad")
    return Paso(conv, Respuesta(f"preguntar_{pendiente}", opciones(catalogo)[pendiente]))


def _confirmacion(conv: Conversacion, palabras: set[str], catalogo: Catalogo) -> Paso:
    if palabras & _SI and not palabras & _NO:
        return Paso(replace(conv, estado="contacto", fallos=0), Respuesta("estado_contacto"))
    if palabras & _NO:
        cambiar = replace(conv, estado="pedido", fallos=0)
        return Paso(cambiar, Respuesta("que_cambiar", REQUERIDOS))
    return _sin_avance(conv, catalogo)


def _derivar(conv: Conversacion, motivo: str) -> Paso:
    derivada = replace(conv, estado="derivada", motivo_derivacion=motivo)
    return Paso(derivada, Respuesta(f"derivar_{motivo}", dato=resumen(conv.slots)))


def _combinar(actuales: Slots, nuevos: Slots) -> Slots:
    """Lo nuevo corrige lo anterior; lo que el mensaje no dice se conserva."""
    cambios: dict[str, Any] = {
        f.name: getattr(nuevos, f.name)
        for f in fields(Slots)
        if f.name != "conflictos" and getattr(nuevos, f.name) is not None
    }
    return replace(actuales, conflictos=(), **cambios)


def resumen(slots: Slots) -> str:
    """Resumen del pedido para confirmar o derivar con todo cargado. Solo datos del catálogo."""
    partes = [
        f"{slots.cantidad} bolsas" if slots.cantidad else None,
        slots.papel,
        slots.medida or slots.medida_fuera_de_catalogo,
        slots.manija,
        slots.logo,
        f"{slots.colores} color(es)" if slots.colores else None,
    ]
    return " · ".join(p for p in partes if p)


FASES_COMUNICACION: Final[dict[str, str]] = {
    "saludo": "inicio",
    "pedido": "especificacion",
    "confirmacion": "confirmacion",
    "precio": "cotizacion",
    "contacto": "contacto",
    "cierre": "cierre",
    "derivada": "derivacion",
}

EVENTOS: Final = (
    "mensaje_inicial",
    "datos_incompletos",
    "datos_completos",
    "confirmar_si",
    "confirmar_no",
    "precio_calculado",
    "sin_precio",
    "pedir_persona",
    "fallos_agotados",
    "fuera_de_catalogo",
    "consulta_faq",
    "contacto_enviado",
)


@dataclass(frozen=True, slots=True)
class TransicionFase:
    """Arista etiquetada del modelo secuencial de diálogo."""

    origen: str
    evento: str
    destino: str


TABLA_TRANSICIONES: Final[tuple[TransicionFase, ...]] = (
    TransicionFase("saludo", "datos_incompletos", "pedido"),
    TransicionFase("saludo", "datos_completos", "confirmacion"),
    TransicionFase("saludo", "consulta_faq", "saludo"),
    TransicionFase("saludo", "pedir_persona", "derivada"),
    TransicionFase("saludo", "fuera_de_catalogo", "derivada"),
    TransicionFase("pedido", "datos_incompletos", "pedido"),
    TransicionFase("pedido", "datos_completos", "confirmacion"),
    TransicionFase("pedido", "fallos_agotados", "derivada"),
    TransicionFase("pedido", "pedir_persona", "derivada"),
    TransicionFase("pedido", "fuera_de_catalogo", "derivada"),
    TransicionFase("confirmacion", "confirmar_si", "contacto"),
    TransicionFase("confirmacion", "confirmar_no", "pedido"),
    TransicionFase("confirmacion", "fallos_agotados", "derivada"),
    TransicionFase("confirmacion", "pedir_persona", "derivada"),
    TransicionFase("contacto", "contacto_enviado", "precio"),
    TransicionFase("contacto", "pedir_persona", "derivada"),
    TransicionFase("precio", "precio_calculado", "cierre"),
    TransicionFase("precio", "sin_precio", "derivada"),
)

_INDICE_TRANSICIONES: Final[dict[tuple[str, str], str]] = {
    (t.origen, t.evento): t.destino for t in TABLA_TRANSICIONES
}


@dataclass(frozen=True, slots=True)
class RegistroTransicion:
    """Paso registrado en la traza secuencial de una conversación."""

    origen: str
    evento: str
    destino: str
    fase_origen: str
    fase_destino: str


@dataclass(frozen=True, slots=True)
class SecuenciaComunicacion:
    """Estado actual y traza secuencial de fases de comunicación."""

    estado: str = "saludo"
    historial: tuple[RegistroTransicion, ...] = field(default_factory=tuple)

    @property
    def fase(self) -> str:
        """Nombre pedagógico de la fase de comunicación actual."""
        return FASES_COMUNICACION[self.estado]

    def aplicar(self, evento: str) -> SecuenciaComunicacion:
        """Aplica un evento si existe transición válida; lanza ValueError si no."""
        destino = siguiente_estado(self.estado, evento)
        if destino is None:
            raise ValueError(f"transición inválida desde {self.estado!r} con evento {evento!r}")
        paso = RegistroTransicion(
            origen=self.estado,
            evento=evento,
            destino=destino,
            fase_origen=FASES_COMUNICACION[self.estado],
            fase_destino=FASES_COMUNICACION[destino],
        )
        return SecuenciaComunicacion(estado=destino, historial=(*self.historial, paso))


def siguiente_estado(origen: str, evento: str) -> str | None:
    """Devuelve el estado destino para `(origen, evento)` o `None` si no está permitido."""
    return _INDICE_TRANSICIONES.get((origen, evento))


def eventos_permitidos(estado: str) -> tuple[str, ...]:
    """Lista los eventos válidos desde `estado` en orden determinista."""
    return tuple(t.evento for t in TABLA_TRANSICIONES if t.origen == estado)


def estados_alcanzables(desde: str = "saludo") -> frozenset[str]:
    """Recorre el grafo de transiciones desde `desde` y devuelve todos los estados alcanzables."""
    if desde not in ESTADOS:
        raise ValueError(f"estado desconocido: {desde!r}")
    visitados: set[str] = {desde}
    pendientes = [desde]
    while pendientes:
        actual = pendientes.pop()
        for t in TABLA_TRANSICIONES:
            if t.origen == actual and t.destino not in visitados:
                visitados.add(t.destino)
                pendientes.append(t.destino)
    return frozenset(visitados)


@dataclass
class EstadoBot:
    """Estado del Agent Bot en una conversación de Chatwoot, con política de WhatsApp."""

    motor: str
    wa_enviado: bool = False
    motivo_wa: str = "desconocido"
    # El motor llegó a derivada o cierre: el próximo mensaje arranca una conversación nueva.
    cerrada: bool = False
    # Un agente humano escribió en la conversación: el bot calla en ella.
    silenciada: bool = False
