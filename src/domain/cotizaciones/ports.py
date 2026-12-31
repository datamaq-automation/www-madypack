# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/cotizaciones/ports.py
"""Puertos de servicios externos de cotizaciones: correo, reseñas, humano y despachador."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal, Protocol

from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.cotizaciones.entities import Cliente, Mensaje, Presupuesto, Registro, TipoEnvio
from src.domain.cotizaciones.value_objects import LineaPedido, Resenas, ValorEstimado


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


class EstrategiaValorGateway(Protocol):
    """Cómo se estima el valor de un canal. Una estrategia por canal."""

    def estimar(
        self, lineas: Sequence[LineaPedido], precios: FuentePreciosGateway
    ) -> ValorEstimado | None:
        """None si no se puede estimar (por ejemplo, falta el precio de una línea)."""
        ...


class ClientesGateway(Protocol):
    def crear(self, cliente: Cliente) -> str: ...

    def buscar(self, identificacion: str) -> str | None: ...


class PresupuestosGateway(Protocol):
    def crear(self, presupuesto: Presupuesto) -> str: ...


class SeguimientoRepository(Protocol):
    def existe(self, id_: int) -> bool: ...

    def marcar_contestada(self, id_: int, momento: datetime) -> bool:
        """Pasa de «nueva» a «contactada» y anota la primera respuesta. False si no era nueva."""
        ...

    def sin_recordar(self) -> list[tuple[int, datetime]]:
        """(número, fecha) de las consultas «nueva», sin purgar y sin recordatorio."""
        ...

    def anotar_recordatorio(self, id_: int, momento: datetime) -> None:
        """La consulta ya salió en un recordatorio."""
        ...


class CotizacionesRepository(Protocol):
    def guardar_si_nueva(
        self,
        registro: Registro,
        *,
        claves_vecinas: tuple[str, ...] = (),
        ventana: timedelta = timedelta(0),
    ) -> tuple[Registro, bool]:
        """Inserta si no existe la clave, ni una de `claves_vecinas` creada a menos de `ventana` del
        registro. Atómico entre procesos. Devuelve (registro guardado, True si se insertó)."""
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
