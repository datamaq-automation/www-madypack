# SPDX-License-Identifier: AGPL-3.0-or-later
"""Máquina de estados del diálogo (SPEC 20): llena los datos del pedido y decide qué responder.

    SALUDO → PEDIDO → CONFIRMACION → PRECIO → CONTACTO → CIERRE
                 ↘ DERIVADA (persona, fuera de catálogo, bajo el mínimo, sin precio, no entiende)

El dominio no escribe textos para el cliente: devuelve una clave de respuesta (por ejemplo
«preguntar_medida») con sus datos y opciones. Los textos son públicos, los aprueba el dueño y se
resuelven afuera. Pregunta solo lo que falta. Tras un mensaje sin nada útil ofrece opciones en
botones; tras el segundo, deriva a una persona. Determinista: sin reloj ni azar.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from typing import Any, Final

from domain.asistente.gramatica import Slots
from domain.asistente.normalizacion import TextoNormalizado
from domain.catalogo.value_objects import CANTIDAD_MINIMA, LOGOS, MANIJAS, MEDIDAS, PAPELES

ESTADOS: Final = ("saludo", "pedido", "confirmacion", "precio", "contacto", "cierre", "derivada")
REQUERIDOS: Final = ("cantidad", "medida", "papel", "manija", "logo")
OPCIONES: Final[dict[str, tuple[str, ...]]] = {
    "cantidad": (),
    "medida": MEDIDAS,
    "papel": PAPELES,
    "manija": MANIJAS,
    "logo": LOGOS,
}
FALLOS_PARA_DERIVAR: Final = 2
_SI: Final = frozenset({"si", "dale", "ok", "correcto", "perfecto", "exacto", "confirmo"})
_NO: Final = frozenset({"no", "incorrecto", "cambiar"})
_PREGUNTAS_FRECUENTES: Final = frozenset({"pedido_minimo", "plazos", "envios", "materiales"})
_SI_NO: Final = ("si", "no")


@dataclass(frozen=True, slots=True)
class Respuesta:
    clave: str
    opciones: tuple[str, ...] = ()
    dato: str | None = None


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


def responder(conv: Conversacion, texto: TextoNormalizado, nuevos: Slots, intencion: str) -> Paso:
    """Un mensaje del cliente, ya analizado (texto, slots e intención)."""
    if conv.estado in ("cierre", "derivada", "precio", "contacto"):
        return Paso(conv, Respuesta(f"estado_{conv.estado}"))
    if intencion == "persona":
        return _derivar(conv, "pedido_del_cliente")
    if intencion in _PREGUNTAS_FRECUENTES and nuevos.vacio():
        return Paso(conv, Respuesta("pregunta_frecuente", dato=intencion))
    if conv.estado == "confirmacion" and nuevos.vacio():
        return _confirmacion(conv, set(texto.palabras))
    return _pedido(conv, nuevos)


def con_precio(conv: Conversacion, precio: Decimal | None) -> Paso:
    """Resultado del motor de precios para el pedido confirmado. None: sin precio, deriva."""
    if conv.estado != "precio":
        raise ValueError(f"el precio llega en el estado «precio», no en «{conv.estado}»")
    # R11: el motor no entrega un precio utilizable (nulo, no finito, no positivo): se deriva.
    if precio is None or not precio.is_finite() or precio <= 0:
        return _derivar(conv, "sin_precio")
    siguiente = replace(conv, estado="contacto", precio=precio)
    return Paso(siguiente, Respuesta("precio", dato=str(precio)))


def contacto_recibido(conv: Conversacion) -> Paso:
    if conv.estado not in ("contacto", "derivada"):
        raise ValueError(f"no se piden datos de contacto en el estado «{conv.estado}»")
    return Paso(replace(conv, estado="cierre"), Respuesta("cierre"))


def _pedido(conv: Conversacion, nuevos: Slots) -> Paso:
    slots = _combinar(conv.slots, nuevos)
    if nuevos.vacio() and conv.estado == "saludo":
        return Paso(replace(conv, estado="pedido"), Respuesta("saludo"))
    if nuevos.vacio():
        return _sin_avance(conv)
    conv = replace(conv, estado="pedido", slots=slots, fallos=0)
    if slots.medida_fuera_de_catalogo is not None:
        return _derivar(conv, "fuera_de_catalogo")
    if nuevos.conflictos:
        campo = nuevos.conflictos[0]
        return Paso(conv, Respuesta(f"aclarar_{campo}", OPCIONES.get(campo, ())))
    if slots.cantidad is not None and slots.cantidad < CANTIDAD_MINIMA:
        return _derivar(conv, "bajo_el_minimo")
    return _siguiente_pregunta(conv)


def _siguiente_pregunta(conv: Conversacion) -> Paso:
    for campo in REQUERIDOS:
        if getattr(conv.slots, campo) is None:
            return Paso(conv, Respuesta(f"preguntar_{campo}", OPCIONES[campo]))
    confirmar = replace(conv, estado="confirmacion")
    return Paso(confirmar, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))


def _sin_avance(conv: Conversacion) -> Paso:
    fallos = conv.fallos + 1
    if fallos >= FALLOS_PARA_DERIVAR:
        return _derivar(replace(conv, fallos=fallos), "no_entiende")
    conv = replace(conv, fallos=fallos)
    if conv.estado == "confirmacion":
        return Paso(conv, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))
    pendiente = next((c for c in REQUERIDOS if getattr(conv.slots, c) is None), "cantidad")
    return Paso(conv, Respuesta(f"preguntar_{pendiente}", OPCIONES[pendiente]))


def _confirmacion(conv: Conversacion, palabras: set[str]) -> Paso:
    if palabras & _SI and not palabras & _NO:
        return Paso(replace(conv, estado="precio", fallos=0), Respuesta("calculando_precio"))
    if palabras & _NO:
        cambiar = replace(conv, estado="pedido", fallos=0)
        return Paso(cambiar, Respuesta("que_cambiar", REQUERIDOS))
    return _sin_avance(conv)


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
