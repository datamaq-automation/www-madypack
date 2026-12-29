# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/fakes.py
"""Dobles de prueba de los puertos. Datos ficticios."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.cotizaciones.entities import Mensaje, Registro
from src.domain.cotizaciones.exceptions import ErrorDeEnvio


class RepositorioEnMemoria:
    def __init__(self) -> None:
        self.registros: dict[str, Registro] = {}
        self.intentos: list[tuple[str, datetime]] = []
        self.rechazos: dict[str, int] = {}
        self.clics_whatsapp: dict[str, int] = {}
        self._siguiente = 1
        self._reclamos: dict[tuple[int, str], datetime] = {}
        self.intentos_envio: dict[tuple[int, str], int] = {}

    def guardar_si_nueva(
        self,
        registro: Registro,
        *,
        claves_vecinas: tuple[str, ...] = (),
        ventana: timedelta = timedelta(0),
    ) -> tuple[Registro, bool]:
        for clave in claves_vecinas:
            vecina = self.registros.get(clave)
            if vecina is not None and abs(registro.creada_en - vecina.creada_en) < ventana:
                return vecina, False
        if registro.clave in self.registros:
            return self.registros[registro.clave], False
        guardado = replace(registro, id=self._siguiente)
        self._siguiente += 1
        self.registros[registro.clave] = guardado
        return guardado, True

    def _por_id(self, id: int) -> str:
        return next(k for k, r in self.registros.items() if r.id == id)

    def reclamar(self, id: int, tipo: str, hasta: datetime, ahora: datetime) -> bool:
        clave = self._por_id(id)
        r = self.registros[clave]
        if tipo == "mail":
            elegible = r.estado_mail == "pendiente"
        else:
            elegible = r.estado_mail == "enviado" and r.estado_confirmacion in (
                "pendiente",
                "fallida",
            )
        previo = self._reclamos.get((id, tipo))
        libre = previo is None or previo < ahora
        if not elegible or not libre:
            return False
        self._reclamos[(id, tipo)] = hasta
        return True

    def terminar(self, id: int, tipo: str, exito: bool) -> None:
        clave = self._por_id(id)
        r = self.registros[clave]
        self._reclamos.pop((id, tipo), None)
        if tipo == "mail":
            if exito:
                self.registros[clave] = replace(r, estado_mail="enviado")
            else:
                self.intentos_envio[(id, tipo)] = self.intentos_envio.get((id, tipo), 0) + 1
        elif exito:
            self.registros[clave] = replace(r, estado_confirmacion="enviada")
        else:
            self.registros[clave] = replace(r, estado_confirmacion="fallida")
            self.intentos_envio[(id, tipo)] = self.intentos_envio.get((id, tipo), 0) + 1

    def listar_reenviables(self, tipo: str, limite: int) -> list[int]:
        ids = []
        for r in sorted(self.registros.values(), key=lambda x: x.id or 0):
            if (tipo == "mail" and r.estado_mail == "pendiente") or (
                tipo != "mail"
                and r.estado_mail == "enviado"
                and r.estado_confirmacion in ("pendiente", "fallida")
            ):
                ids.append(r.id or 0)
        return ids[:limite]

    def obtener(self, id: int) -> Registro | None:
        return next((r for r in self.registros.values() if r.id == id), None)

    def contar_rechazo(self, motivo: str, momento: datetime) -> None:
        self.rechazos[motivo] = self.rechazos.get(motivo, 0) + 1

    def contar_clic_whatsapp(self, canal: str, momento: datetime) -> None:
        self.clics_whatsapp[canal] = self.clics_whatsapp.get(canal, 0) + 1

    def registrar_intento_y_contar(self, ip_hash: str, momento: datetime, desde: datetime) -> int:
        self.intentos.append((ip_hash, momento))
        return sum(1 for h, m in self.intentos if h == ip_hash and m >= desde)

    def contar_cotizaciones_de(self, email: str, desde: datetime) -> int:
        return sum(
            1
            for r in self.registros.values()
            if r.cotizacion.email.lower() == email.lower() and r.creada_en >= desde
        )

    def contar_intentos(self, ip_hash: str, desde: datetime) -> int:
        return sum(1 for h, m in self.intentos if h == ip_hash and m >= desde)

    def primera_marca_en_ventana(self, ip_hash: str, desde: datetime) -> int | None:
        marcas = [int(m.timestamp()) for h, m in self.intentos if h == ip_hash and m >= desde]
        return min(marcas) if marcas else None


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


class PreciosFalsos:
    """Fuente de precios de prueba: un mapa combinación → precio. Registra las consultas."""

    origen = "falso"

    def __init__(self, precios: Mapping[Combinacion, Decimal]) -> None:
        self._precios = dict(precios)
        self.consultas: list[tuple[Combinacion, int]] = []

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        self.consultas.append((combinacion, cantidad.unidades))
        return self._precios.get(combinacion)
