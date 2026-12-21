# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/importador_produccion_sql.py
"""Importa tiradas a la base (DB-API: MySQL o SQLite). Idempotente por huella del archivo.

Una carga nueva escribe produccion_mensual, tirada e importacion en una transacción. Si un período
ya tiene datos de otra carga de la misma fuente, falla: no sobrescribe nada en silencio.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from src.domain.costeo.value_objects import RegistroTirada


class ConflictoDeImportacion(RuntimeError):
    """Un período ya tiene datos de otra carga de la misma fuente."""


def importar(
    conexion: Any,
    registros: list[RegistroTirada],
    *,
    huella: str,
    fuente: str,
    conteos: str,
    marcador: str = "%s",
    ahora: datetime | None = None,
) -> str:
    """Devuelve «importado» o «ya_importado». Lanza ConflictoDeImportacion sin escribir nada."""
    cur = conexion.cursor()
    cur.execute(f"SELECT version FROM importacion WHERE huella_archivo = {marcador}", (huella,))
    if cur.fetchone() is not None:
        return "ya_importado"
    version = huella[:12]
    bolsas: Counter[str] = Counter()
    for registro in registros:
        bolsas[registro.periodo] += registro.cantidad_buena
    try:
        _verificar_sin_conflicto(cur, sorted(bolsas), fuente, marcador)
        _escribir(cur, registros, bolsas, version, fuente, marcador)
        cur.execute(
            "INSERT INTO importacion (version, fecha, huella_archivo, conteos) "
            f"VALUES ({marcador}, {marcador}, {marcador}, {marcador})",
            (version, (ahora or datetime.now()).isoformat(sep=" "), huella, conteos),
        )
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    return "importado"


def _verificar_sin_conflicto(cur: Any, periodos: list[str], fuente: str, marcador: str) -> None:
    for periodo in periodos:
        cur.execute(
            f"SELECT 1 FROM produccion_mensual WHERE periodo = {marcador} AND fuente = {marcador}",
            (periodo, fuente),
        )
        if cur.fetchone() is not None:
            raise ConflictoDeImportacion(
                f"el período {periodo} ya tiene datos de la fuente {fuente}"
            )


def _escribir(
    cur: Any,
    registros: list[RegistroTirada],
    bolsas: Counter[str],
    version: str,
    fuente: str,
    marcador: str,
) -> None:
    for periodo in sorted(bolsas):
        cur.execute(
            "INSERT INTO produccion_mensual "
            "(periodo, fuente, bolsas_buenas, version_importacion) "
            f"VALUES ({marcador}, {marcador}, {marcador}, {marcador})",
            (periodo, fuente, bolsas[periodo], version),
        )
    for indice, r in enumerate(registros):
        cur.execute(
            "INSERT INTO tirada (id_tirada, fecha, medida, papel, cantidad_buena, "
            "cantidad_mala, kilos_papel, kilos_buenos, kilos_malos) "
            f"VALUES ({', '.join([marcador] * 9)})",
            (
                f"{version}-{indice}",
                r.fecha.isoformat(),
                r.medida,
                r.papel,
                r.cantidad_buena,
                r.cantidad_mala,
                str(r.kilos_papel),
                str(r.kilos_buenos),
                str(r.kilos_malos),
            ),
        )
