# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos: lo que la aplicación necesita del exterior. Los adaptadores los implementan."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol

from domain.catalogo.value_objects import Cantidad, Combinacion
from domain.cotizaciones.entities import Mensaje
from domain.cotizaciones.value_objects import LineaPedido, Resenas, ValorEstimado


class Correo(Protocol):
    def enviar(self, mensaje: Mensaje) -> None:
        """Lanza ErrorDeEnvio si no se pudo entregar al servidor de correo."""
        ...


class Despachador(Protocol):
    """Ejecuta un trabajo fuera del camino de la respuesta (los envíos de mail). Sin hilos: se
    llama con el trabajo y vuelve de inmediato. Quien lo implementa decide dónde corre."""

    def despachar(self, trabajo: Callable[[], None]) -> None: ...


class Reloj(Protocol):
    def ahora(self) -> datetime:
        """Momento actual con zona horaria UTC."""
        ...


class FuentePrecios(Protocol):
    """De dónde sale el precio de una bolsa. `origen` identifica la fuente en el valor estimado."""

    origen: str

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        """Precio sin IVA en ARS, o None si esa combinación no tiene precio."""
        ...


class EstrategiaValor(Protocol):
    """Cómo se estima el valor de un canal. Una estrategia por canal."""

    def estimar(
        self, lineas: Sequence[LineaPedido], precios: FuentePrecios
    ) -> ValorEstimado | None:
        """None si no se puede estimar (por ejemplo, falta el precio de una línea)."""
        ...


class FuenteResenas(Protocol):
    def obtener(self) -> Resenas:
        """Reseñas públicas para la web. Nunca lanza: sin datos devuelve `Resenas.vacia()`."""
        ...


class VerificadorHumano(Protocol):
    def verificar(self, token: str, ip: str) -> Literal["valido", "invalido", "no_disponible"]:
        """Comprueba que quien envía el formulario es una persona. Nunca lanza.
        "no_disponible": no se pudo decidir (el servicio externo no respondió)."""
        ...


class ConfiguracionDePrecios(Protocol):
    """Lo que devuelve el constructor de precios de la raíz de composición: la fuente activa y un
    resumen sin costos ni márgenes para /api/health."""

    precios: FuentePrecios

    def resumen(self) -> dict[str, object]: ...
