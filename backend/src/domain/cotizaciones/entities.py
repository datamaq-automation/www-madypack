# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entidades de cotizaciones: cotización, líneas, seguimiento y bandeja de salida."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from domain.catalogo.value_objects import (
    Cantidad,
    Combinacion,
    Medida,
)

BASE_SEGUNDOS = 60

TOPE_SEGUNDOS = 6 * 3600

INTENTOS_MAXIMOS = 8


class Estado(Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    FALLIDO = "fallido"  # agotados los intentos: requiere atención


@dataclass(frozen=True, slots=True)
class Entrada:
    clave_externa: str
    tipo: str  # p. ej. "presupuesto" o "cliente"
    huella: str
    cuerpo: dict[str, Any] | None  # None una vez confirmada (se purga)
    estado: Estado
    intentos: int
    proximo: datetime
    creada_en: datetime
    ultimo_error: str = ""  # tipo de error, sin datos
    referencia_externa: str | None = None
    alerta: bool = False


@dataclass(frozen=True, slots=True)
class LineaBolsa:
    papel: str
    manija: str
    medida: str
    logo: str
    cantidad: int


@dataclass(frozen=True, slots=True)
class Seguimiento:
    """Lo que el export necesita del seguimiento de una cotización. Sin datos personales."""

    estado: str
    creada_en: datetime
    primera_respuesta_en: datetime | None = None


@dataclass(frozen=True, slots=True)
class LineaPedido:
    """Una línea del pedido: qué bolsa y cuántas unidades."""

    combinacion: Combinacion
    cantidad: Cantidad


@dataclass(frozen=True, slots=True)
class Cotizacion:
    nombre: str
    empresa: str
    email: str
    celular: str
    bolsas: tuple[LineaBolsa, ...]
    comentarios: str
    acepta_promociones: bool

    @property
    def total(self) -> int:
        return sum(linea.cantidad for linea in self.bolsas)

    def lineas_pedido(self) -> tuple[LineaPedido, ...]:
        """Las bolsas como líneas del catálogo. Lanza ValueError si una bolsa no tiene todas sus
        opciones: el formulario las deja optativas, y una combinación incompleta no tiene precio."""
        return tuple(
            LineaPedido(
                Combinacion(linea.papel, linea.manija, Medida(linea.medida), linea.logo),
                Cantidad(linea.cantidad),
            )
            for linea in self.bolsas
        )

    def contenido(self) -> dict[str, object]:
        """Campos normalizados, en orden estable. Sirve para huellas y para plantillas."""
        return {
            "nombre": self.nombre,
            "empresa": self.empresa,
            "email": self.email,
            "celular": self.celular,
            "bolsas": [
                {
                    "papel": linea.papel,
                    "manija": linea.manija,
                    "medida": linea.medida,
                    "logo": linea.logo,
                    "cantidad": linea.cantidad,
                }
                for linea in self.bolsas
            ],
            "comentarios": self.comentarios,
            "acepta_promociones": self.acepta_promociones,
        }
