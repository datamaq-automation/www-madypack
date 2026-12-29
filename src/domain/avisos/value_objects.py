# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/avisos/value_objects.py
"""Qué se vigila, qué dio cada revisión y qué se avisó antes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Tipo(Enum):
    RESPALDO = "respaldo"
    RESPALDO_R2 = "respaldo_r2"
    COPIAS = "copias"
    SSH = "ssh"
    CERTIFICADOS = "certificados"
    SITIO = "sitio"
    TAREA = "tarea"


@dataclass(frozen=True, slots=True)
class Chequeo:
    """`origen` es un archivo, un patrón de archivos, una URL o una tarea, según el tipo.
    `esperados` son los dominios que tienen que figurar en el estado de certificados."""

    nombre: str
    tipo: Tipo
    origen: str
    esperados: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EstadoTarea:
    """Una tarea programada. `solo_ensaya`: cuenta lo que haría y no cambia nada. `ultima` es la
    corrida más nueva que se conoce; `encendida_desde`, para una tarea que todavía no corrió."""

    instalada: bool = True
    encendida: bool = True
    termino_bien: bool = True
    solo_ensaya: bool = False
    ultima: datetime | None = None
    encendida_desde: datetime | None = None


@dataclass(frozen=True, slots=True)
class Marca:
    """Memoria de una falla. `avisado` es el último detalle enviado; vacío si no se avisó. `clave`
    distingue dos fallas con el mismo detalle; no se muestra."""

    seguidas: int
    avisado: str = ""
    enviado: datetime | None = None
    clave: str = ""
