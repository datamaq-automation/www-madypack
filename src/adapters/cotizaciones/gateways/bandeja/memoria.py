# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/bandeja/memoria.py
"""Bandeja de salida en memoria: adaptador para pruebas. Las reglas están en el dominio."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.domain.cotizaciones.services import a_enviar, confirmar, encolar, registrar_fallo
from src.domain.cotizaciones.value_objects import Entrada


class BandejaMemoriaGateway:
    def __init__(self) -> None:
        self._entradas: dict[str, Entrada] = {}

    def encolar(
        self, clave_externa: str, tipo: str, cuerpo: dict[str, Any], ahora: datetime
    ) -> Entrada:
        self._entradas, entrada = encolar(self._entradas, clave_externa, tipo, cuerpo, ahora)
        return entrada

    def a_enviar(self, ahora: datetime, limite: int = 50) -> list[Entrada]:
        return a_enviar(self._entradas, ahora, limite)

    def fallo(self, clave_externa: str, ahora: datetime, tipo_error: str) -> Entrada:
        nueva = registrar_fallo(self._entradas[clave_externa], ahora, tipo_error)
        self._entradas[clave_externa] = nueva
        return nueva

    def confirmar(self, clave_externa: str, referencia_externa: str) -> Entrada:
        nueva = confirmar(self._entradas[clave_externa], referencia_externa)
        self._entradas[clave_externa] = nueva
        return nueva

    def obtener(self, clave_externa: str) -> Entrada | None:
        return self._entradas.get(clave_externa)
