# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puerto de persistencia de cotizaciones: lo que el dominio necesita guardar y leer."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from domain.cotizaciones.entities import Registro, TipoEnvio


class CotizacionesRepository(Protocol):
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
