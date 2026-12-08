# SPDX-License-Identifier: AGPL-3.0-or-later
"""Valores con historial y vigencia (decisión del dueño, 29/11/2026: los valores viven fuera del
control de versiones).

Un valor tiene una clave (p. ej. «costo_hora_variable/maquina_1»), un contenido y un período de
vigencia
(desde, hasta). Reglas:
- Un valor nuevo cierra el anterior: el anterior queda con «hasta» igual al «desde» del nuevo.
- No se cambia el pasado: un valor no puede empezar antes ni en el mismo día que el último vigente.
- Quién lo cambió y cuándo queda registrado (auditoría ISO 9001). Nunca se borra un valor.
- Sin valor vigente en una fecha, no hay valor: el llamador lo trata como «pendiente».

Dominio puro: sin frameworks ni base de datos. El repositorio que lo guarda es un puerto
(`RepositorioDeValores`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ValorVigente:
    clave: str
    contenido: str  # número o texto, como texto: el dominio lo interpreta
    desde: date
    hasta: date | None  # None = vigente hoy
    registrado_por: str
    registrado_en: datetime

    def vigente_en(self, fecha: date) -> bool:
        return self.desde <= fecha and (self.hasta is None or fecha < self.hasta)


class ValorNoAplicable(ValueError):
    """El cambio viola la regla de vigencia (empieza antes o el mismo día que el último vigente)."""


class RepositorioDeValores(Protocol):
    def vigente(self, clave: str, fecha: date) -> ValorVigente | None:
        """El valor vigente de la clave en esa fecha, o None si no hay (pendiente)."""
        ...

    def registrar(
        self,
        clave: str,
        contenido: str,
        desde: date,
        registrado_por: str,
        registrado_en: datetime,
    ) -> ValorVigente:
        """Guarda un valor nuevo y cierra el anterior. Lanza ValorNoAplicable si viola la
        vigencia."""
        ...

    def historial(self, clave: str) -> list[ValorVigente]:
        """Todos los valores de la clave, del más viejo al más nuevo. Nunca se borran."""
        ...


def validar_cambio(ultimo: ValorVigente | None, desde: date) -> None:
    """Un cambio nuevo no puede empezar antes ni el mismo día que el último valor de la clave."""
    if ultimo is not None and desde <= ultimo.desde:
        raise ValorNoAplicable(
            f"el valor de {ultimo.clave} ya empezó el {ultimo.desde.isoformat()}: "
            "un cambio nuevo tiene que empezar después"
        )


def cerrar_vigente(ultimo: ValorVigente, desde: date) -> ValorVigente:
    """El valor anterior queda vigente hasta el día en que empieza el nuevo. Devuelve la copia
    cerrada."""
    return ValorVigente(
        clave=ultimo.clave,
        contenido=ultimo.contenido,
        desde=ultimo.desde,
        hasta=desde,
        registrado_por=ultimo.registrado_por,
        registrado_en=ultimo.registrado_en,
    )
