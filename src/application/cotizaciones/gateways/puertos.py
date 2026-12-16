# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puertos: lo que la aplicación necesita del exterior. Los adaptadores los implementan."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol

from application.cotizaciones.dtos import Mensaje, Registro, TipoEnvio
from domain.catalogo.value_objects import Cantidad, Combinacion
from domain.cotizaciones.value_objects import LineaPedido, Resenas, ValorEstimado


class ErrorDeEnvio(Exception):
    """El correo no salió. No incluye datos personales.

    `tipo` es el nombre de la excepción original (p. ej. "SMTPAuthenticationError").
    `codigo` es el código de respuesta SMTP, si el servidor respondió con uno.
    `detalle` es el texto de la respuesta SMTP, sin direcciones de correo (lo limpia el adaptador).
    """

    def __init__(self, tipo: str, codigo: int | None = None, detalle: str = "") -> None:
        super().__init__(tipo)
        self.tipo = tipo
        self.codigo = codigo
        self.detalle = detalle


class RepositorioCotizaciones(Protocol):
    def guardar_si_nueva(self, registro: Registro) -> tuple[Registro, bool]:
        """Inserta si la clave no existe. Devuelve (registro guardado, True si se insertó)."""
        ...

    def reclamar(self, id: int, tipo: TipoEnvio, hasta: datetime, ahora: datetime) -> bool:
        """Toma el derecho a enviar. Atómico: solo un proceso lo obtiene a la vez."""
        ...

    def terminar(self, id: int, tipo: TipoEnvio, exito: bool) -> None:
        """Cierra el reclamo: enviado, o pendiente/fallida con un intento más."""
        ...

    def listar_reenviables(self, tipo: TipoEnvio, limite: int) -> list[int]: ...

    def obtener(self, id: int) -> Registro | None: ...

    def registrar_intento_y_contar(self, ip_hash: str, momento: datetime, desde: datetime) -> int:
        """Registra el intento y cuenta los de esa IP desde `desde`, en una sola operación
        atómica. Así varios procesos (workers) no pueden colarse por encima del límite."""
        ...

    def contar_cotizaciones_de(self, email: str, desde: datetime) -> int:
        """Cotizaciones con ese email (sin distinguir mayúsculas) creadas desde `desde`."""
        ...

    def contar_rechazo(self, motivo: str, momento: datetime) -> None:
        """Suma 1 al contador del día de negocio de `momento` para ese motivo. Solo cuenta: no
        guarda IP, hash ni contenido."""
        ...

    def contar_clic_whatsapp(self, canal: str, momento: datetime) -> None:
        """Suma 1 a los clics a WhatsApp del día de negocio de `momento` para ese canal de
        atribución (SPEC 20). Solo cuenta: no guarda IP, hash ni contenido."""
        ...

    def contar_intentos(self, ip_hash: str, desde: datetime) -> int:
        """Intentos de esa IP desde `desde`, sin registrar ninguno (solo lectura)."""
        ...

    def primera_marca_en_ventana(self, ip_hash: str, desde: datetime) -> int | None:
        """Marca (epoch en segundos) del intento más antiguo de esa IP desde `desde`, o None."""
        ...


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
