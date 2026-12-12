# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bandeja de salida (outbox) para enviar a Xubio sin perder consultas.

Diseño: docs/uso-de-xubio-en-madypack.md. Reglas puras, sin infraestructura:
- Encolar es idempotente por clave externa: mismo cuerpo, mismo resultado. Otro cuerpo con la
  misma clave es conflicto: así no hay presupuestos duplicados aunque se reintente.
- Un fallo reprograma el intento con retroceso exponencial, con tope. Agotados los intentos, queda
  «fallido» y se marca para alerta: no se reintenta sola.
- Al confirmar, se purga el cuerpo y queda solo la referencia externa.
- Los errores se guardan como tipo, nunca con datos personales ni credenciales.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

BASE_SEGUNDOS = 60
TOPE_SEGUNDOS = 6 * 3600
INTENTOS_MAXIMOS = 8


class Estado(Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    FALLIDO = "fallido"  # agotados los intentos: requiere atención


class ConflictoDeCuerpo(ValueError):
    """La clave externa ya existe con otro cuerpo."""


def huella_del_cuerpo(cuerpo: dict[str, Any]) -> str:
    """Huella estable del cuerpo (claves ordenadas): sirve para la idempotencia."""
    serializado = json.dumps(cuerpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def proximo_intento(ahora: datetime, intentos: int) -> datetime:
    """Retroceso exponencial: 60 s, 120 s, 240 s… con tope de 6 horas."""
    segundos = min(BASE_SEGUNDOS * (2 ** max(intentos - 1, 0)), TOPE_SEGUNDOS)
    return ahora + timedelta(seconds=segundos)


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


def encolar(
    existentes: dict[str, Entrada],
    clave_externa: str,
    tipo: str,
    cuerpo: dict[str, Any],
    ahora: datetime,
) -> tuple[dict[str, Entrada], Entrada]:
    """Agrega una entrada, o devuelve la existente si el cuerpo es el mismo (si no, conflicto)."""
    huella = huella_del_cuerpo(cuerpo)
    if clave_externa in existentes:
        previa = existentes[clave_externa]
        if previa.huella != huella:
            raise ConflictoDeCuerpo(f"la clave {clave_externa} ya existe con otro cuerpo")
        return existentes, previa
    nueva = Entrada(
        clave_externa=clave_externa,
        tipo=tipo,
        huella=huella,
        cuerpo=cuerpo,
        estado=Estado.PENDIENTE,
        intentos=0,
        proximo=ahora,
        creada_en=ahora,
    )
    return {**existentes, clave_externa: nueva}, nueva


def a_enviar(existentes: dict[str, Entrada], ahora: datetime, limite: int) -> list[Entrada]:
    """Entradas pendientes cuyo próximo intento ya llegó, más antiguas primero."""
    listas = [e for e in existentes.values() if e.estado is Estado.PENDIENTE and e.proximo <= ahora]
    return sorted(listas, key=lambda e: (e.proximo, e.creada_en))[:limite]


def registrar_fallo(entrada: Entrada, ahora: datetime, tipo_error: str) -> Entrada:
    """Un intento fallido: reprograma con retroceso, o pasa a fallido con alerta al agotarlos."""
    intentos = entrada.intentos + 1
    if intentos >= INTENTOS_MAXIMOS:
        return replace(
            entrada,
            intentos=intentos,
            estado=Estado.FALLIDO,
            ultimo_error=tipo_error,
            alerta=True,
        )
    return replace(
        entrada,
        intentos=intentos,
        proximo=proximo_intento(ahora, intentos),
        ultimo_error=tipo_error,
    )


def confirmar(entrada: Entrada, referencia_externa: str) -> Entrada:
    """Xubio confirmó: se purga el cuerpo y queda solo la referencia."""
    if not referencia_externa:
        raise ValueError("la confirmación necesita la referencia externa")
    return replace(
        entrada,
        estado=Estado.CONFIRMADO,
        cuerpo=None,
        referencia_externa=referencia_externa,
        ultimo_error="",
        alerta=False,
    )
