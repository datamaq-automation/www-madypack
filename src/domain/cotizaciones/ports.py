# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos de servicios externos de cotizaciones: correo, reseñas, humano y despachador."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Literal, Protocol

<<<<<<< HEAD
from domain.catalogo.value_objects import Cantidad, Combinacion
from domain.cotizaciones.entities import Mensaje
from domain.cotizaciones.value_objects import LineaPedido, Resenas, ValorEstimado
=======
from domain.cotizaciones.entities import Cliente, Mensaje, Presupuesto
from domain.cotizaciones.value_objects import Resenas
>>>>>>> 1a1bcb1 (refactor(cotizaciones): mover puertos y entidades de clientes_presupuestos al dominio)


class CorreoGateway(Protocol):
    def enviar(self, mensaje: Mensaje) -> None:
        """Lanza ErrorDeEnvio si no se pudo entregar al servidor de correo."""
        ...


class DespachadorGateway(Protocol):
    """Ejecuta un trabajo fuera del camino de la respuesta (los envíos de mail). Sin hilos: se
    llama con el trabajo y vuelve de inmediato. Quien lo implementa decide dónde corre."""

    def despachar(self, trabajo: Callable[[], None]) -> None: ...


class FuenteResenasGateway(Protocol):
    def obtener(self) -> Resenas:
        """Reseñas públicas para la web. Nunca lanza: sin datos devuelve `Resenas.vacia()`."""
        ...


class TurnstileGateway(Protocol):
    def verificar(self, token: str, ip: str) -> Literal["valido", "invalido", "no_disponible"]:
        """Comprueba que quien envía el formulario es una persona. Nunca lanza.
        "no_disponible": no se pudo decidir (el servicio externo no respondió)."""
        ...


<<<<<<< HEAD
class FuentePreciosGateway(Protocol):
    """De dónde sale el precio de una bolsa. `origen` identifica la fuente en el valor estimado."""

    origen: str

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        """Precio sin IVA en ARS, o None si esa combinación no tiene precio."""
        ...


class ConfiguracionDePreciosGateway(Protocol):
    """Lo que devuelve el constructor de precios de la raíz de composición: la fuente activa y un
    resumen sin costos ni márgenes para /api/health."""

    precios: FuentePreciosGateway

    def resumen(self) -> dict[str, object]: ...


class EstrategiaValor(Protocol):
    """Cómo se estima el valor de un canal. Una estrategia por canal."""

    def estimar(
        self, lineas: Sequence[LineaPedido], precios: FuentePreciosGateway
    ) -> ValorEstimado | None:
        """None si no se puede estimar (por ejemplo, falta el precio de una línea)."""
        ...
=======
class ClientesPort(Protocol):
    def crear(self, cliente: Cliente) -> str: ...

    def buscar(self, identificacion: str) -> str | None: ...


class PresupuestosPort(Protocol):
    def crear(self, presupuesto: Presupuesto) -> str: ...
>>>>>>> 1a1bcb1 (refactor(cotizaciones): mover puertos y entidades de clientes_presupuestos al dominio)
