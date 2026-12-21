# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/tiradas_csv.py
"""Lector de tiradas desde un CSV local con permisos 0600 (fuera del repo).

Faltan encabezados: rechaza el archivo entero. Una fila mala se cuenta por motivo y sigue.
Los informes no muestran valores.
"""

from __future__ import annotations

import csv
import stat
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from src.domain.costeo.value_objects import InformeDeCalidad, RegistroTirada

ENCABEZADOS = (
    "periodo",
    "fecha",
    "medida",
    "papel",
    "cantidad_buena",
    "cantidad_mala",
    "kilos_papel",
    "kilos_buenos",
    "kilos_malos",
)


class TiradasInvalidas(ValueError):
    """El archivo no se puede leer: permisos, encabezados o formato."""


def leer_tiradas(ruta: Path) -> tuple[list[RegistroTirada], InformeDeCalidad]:
    if stat.S_IMODE(ruta.stat().st_mode) != 0o600:
        raise TiradasInvalidas("el archivo debe tener permisos 0600")
    informe = InformeDeCalidad()
    registros: list[RegistroTirada] = []
    with ruta.open(newline="", encoding="utf-8") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames is None or not set(ENCABEZADOS) <= set(lector.fieldnames):
            raise TiradasInvalidas("faltan encabezados requeridos")
        for fila in lector:
            informe.leidas += 1
            registro, motivo = _fila(fila)
            if registro is None:
                informe.rechazos[motivo] += 1
            else:
                registros.append(registro)
                informe.aceptadas += 1
    return registros, informe


def _fila(fila: dict[str, str]) -> tuple[RegistroTirada | None, str]:
    try:
        fecha = date.fromisoformat(fila["fecha"])
    except ValueError:
        return None, "fecha_invalida"
    periodo = fecha.strftime("%Y-%m")
    if not fila["medida"].strip() or not fila["papel"].strip():
        return None, "medida_o_papel_vacio"
    try:
        buena = int(fila["cantidad_buena"])
        mala = int(fila["cantidad_mala"])
        kilos = [Decimal(fila[k]) for k in ("kilos_papel", "kilos_buenos", "kilos_malos")]
    except (ValueError, InvalidOperation):
        return None, "numero_invalido"
    if buena < 0 or mala < 0 or any(k < 0 for k in kilos):
        return None, "valor_negativo"
    return (
        RegistroTirada(
            periodo, fecha, fila["medida"].strip(), fila["papel"].strip(), buena, mala, *kilos
        ),
        "",
    )
