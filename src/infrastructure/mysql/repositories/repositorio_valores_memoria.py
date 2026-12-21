# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/mysql/repositories/repositorio_valores_memoria.py
"""Adaptador en memoria del ValoresRepository: para pruebas y ensayos. No persiste nada.

El adaptador MySQL (siguiente PR) cumple el mismo puerto y pasa las mismas pruebas de contrato.
"""

from __future__ import annotations

from datetime import date, datetime

from src.domain.costeo.services import cerrar_vigente, validar_cambio
from src.domain.costeo.value_objects import ValorVigente


class RepositorioDeValoresEnMemoria:
    def __init__(self) -> None:
        self._historiales: dict[str, list[ValorVigente]] = {}

    def vigente(self, clave: str, fecha: date) -> ValorVigente | None:
        for valor in reversed(self._historiales.get(clave, [])):
            if valor.vigente_en(fecha):
                return valor
        return None

    def registrar(
        self,
        clave: str,
        contenido: str,
        desde: date,
        registrado_por: str,
        registrado_en: datetime,
    ) -> ValorVigente:
        historial = self._historiales.setdefault(clave, [])
        ultimo = historial[-1] if historial else None
        validar_cambio(ultimo, desde)
        if ultimo is not None and ultimo.hasta is None:
            historial[-1] = cerrar_vigente(ultimo, desde)
        nuevo = ValorVigente(
            clave=clave,
            contenido=contenido,
            desde=desde,
            hasta=None,
            registrado_por=registrado_por,
            registrado_en=registrado_en,
        )
        historial.append(nuevo)
        return nuevo

    def historial(self, clave: str) -> list[ValorVigente]:
        return list(self._historiales.get(clave, []))
