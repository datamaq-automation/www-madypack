# SPDX-License-Identifier: AGPL-3.0-or-later
"""Producción histórica desde un CSV agregado, fuera del repo (mismo criterio que los parámetros).

Variable: PRODUCCION_HISTORICA_RUTA. Formato: encabezado `mes,bolsas`; mes AAAA-MM; bolsas entero o
decimal sin separador de miles. El archivo debe tener permisos 0600 (sin lectura de grupo ni otros),
como el YAML de costos. Ante cualquier problema lanza ProduccionInvalida con un mensaje sin valores.

Fuente futura (no cableada): el parte diario del repo parte-diario o Xubio, cuando guarden la
producción por mes. Mientras tanto, el dueño carga el agregado mensual en este CSV.
"""

from __future__ import annotations

import csv
import os
import stat
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path

from domain.costeo.capacidad.produccion_historica import ProduccionMensual

VARIABLE = "PRODUCCION_HISTORICA_RUTA"


class ProduccionInvalida(ValueError):
    """El CSV de producción no sirve. El mensaje nombra el problema, nunca los valores."""


def ruta_desde_entorno(entorno: Mapping[str, str] | None = None) -> Path:
    valor = (os.environ if entorno is None else entorno).get(VARIABLE, "").strip()
    if not valor:
        raise ProduccionInvalida(f"falta la variable {VARIABLE}")
    return Path(valor)


class ProduccionDesdeCsv:
    """Adaptador del puerto ProduccionHistorica. Lee el archivo cada vez: sin caché oculta."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def meses(self) -> list[ProduccionMensual]:
        try:
            modo = stat.S_IMODE(self._ruta.stat().st_mode)
        except FileNotFoundError:
            raise ProduccionInvalida("no existe el archivo de producción") from None
        if modo & 0o077:
            raise ProduccionInvalida("el archivo de producción tiene permisos abiertos (use 0600)")
        with self._ruta.open(newline="", encoding="utf-8") as archivo:
            filas = list(csv.DictReader(archivo))
        if filas and set(filas[0].keys()) != {"mes", "bolsas"}:
            raise ProduccionInvalida("el encabezado debe ser exactamente: mes,bolsas")
        return [_fila(fila, n) for n, fila in enumerate(filas, start=2)]


def _fila(fila: dict[str, str], linea: int) -> ProduccionMensual:
    try:
        bolsas = Decimal((fila.get("bolsas") or "").strip())
    except InvalidOperation:
        raise ProduccionInvalida(f"línea {linea}: bolsas no numéricas") from None
    try:
        return ProduccionMensual(mes=(fila.get("mes") or "").strip(), bolsas=bolsas)
    except ValueError:
        raise ProduccionInvalida(f"línea {linea}: mes o bolsas fuera de formato") from None
