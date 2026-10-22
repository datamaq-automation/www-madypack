"""Dobles de prueba de los puertos. Datos ficticios."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from cotizaciones.application.modelos import EstadoConfirmacion, EstadoMail, Mensaje, Registro
from cotizaciones.application.puertos import ErrorDeEnvio


class RepositorioEnMemoria:
    def __init__(self) -> None:
        self.registros: dict[str, Registro] = {}
        self.intentos: list[tuple[str, datetime]] = []
        self._siguiente = 1

    def guardar_si_nueva(self, registro: Registro) -> tuple[Registro, bool]:
        if registro.clave in self.registros:
            return self.registros[registro.clave], False
        guardado = replace(registro, id=self._siguiente)
        self._siguiente += 1
        self.registros[registro.clave] = guardado
        return guardado, True

    def _por_id(self, id: int) -> str:
        return next(k for k, r in self.registros.items() if r.id == id)

    def actualizar_estado_mail(self, id: int, estado: EstadoMail) -> None:
        clave = self._por_id(id)
        self.registros[clave] = replace(self.registros[clave], estado_mail=estado)

    def actualizar_estado_confirmacion(self, id: int, estado: EstadoConfirmacion) -> None:
        clave = self._por_id(id)
        self.registros[clave] = replace(self.registros[clave], estado_confirmacion=estado)

    def registrar_intento(self, ip_hash: str, momento: datetime) -> None:
        self.intentos.append((ip_hash, momento))

    def contar_intentos(self, ip_hash: str, desde: datetime) -> int:
        return sum(1 for h, m in self.intentos if h == ip_hash and m >= desde)


class CorreoEnMemoria:
    def __init__(self, fallar_en: set[str] | None = None) -> None:
        self.enviados: list[Mensaje] = []
        self.fallar_en = fallar_en or set()  # "madypack" o "confirmacion"

    def enviar(self, mensaje: Mensaje) -> None:
        clave = "confirmacion" if "Recibimos" in mensaje.asunto else "madypack"
        if clave in self.fallar_en:
            raise ErrorDeEnvio("simulado")
        self.enviados.append(mensaje)


class RelojFijo:
    def __init__(self, momento: datetime | None = None) -> None:
        self.momento = momento or datetime(2026, 10, 22, 12, 0, tzinfo=UTC)

    def ahora(self) -> datetime:
        return self.momento

    def avanzar(self, segundos: int) -> None:
        self.momento = self.momento + timedelta(seconds=segundos)


def hash_ip_de_prueba(ip: str) -> str:
    return "hash-" + ip
