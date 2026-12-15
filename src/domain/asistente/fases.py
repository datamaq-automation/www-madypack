# SPDX-License-Identifier: AGPL-3.0-or-later
"""Modelo secuencial explícito de las fases de la comunicación del asistente (#266).

Formaliza los estados de ``Conversacion`` (``ESTADOS``) como un autómata finito determinista
inspeccionable con tabla de transiciones, eventos de entrada y traza secuencial.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from domain.asistente.value_objects import ESTADOS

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
