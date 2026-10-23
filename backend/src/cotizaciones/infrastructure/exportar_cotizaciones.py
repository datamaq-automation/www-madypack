"""Comando del export diario agregado de cotizaciones: fecha, total y estado. Sin datos personales.

Uso: python -m cotizaciones.infrastructure.exportar_cotizaciones [--fecha AAAA-MM-DD]

Variables:
  RUTA_BASE_DATOS            base SQLite (default: datos/madypack.db).
  EXPORT_COTIZACIONES_RUTA   archivo de salida (default: datos/exportes/cotizaciones-agregado.json).

Lee la base en solo lectura y escribe el JSON de forma atómica, con permisos 0600.
Es idempotente: con los mismos datos produce el mismo archivo.
La programación diaria la define DevOps.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from cotizaciones.domain.exportes import ZONA_NEGOCIO, construir_export, dia_de_negocio
from cotizaciones.infrastructure.config import RAIZ_REPO, cargar_ajustes

RUTA_SALIDA_POR_DEFECTO = RAIZ_REPO / "datos" / "exportes" / "cotizaciones-agregado.json"


def leer_creaciones(ruta_db: Path) -> list[tuple[str, str]]:
    """(creada_en, estado_mail) de cada cotización. Solo lectura: nunca crea ni modifica la base."""
    if not ruta_db.is_file():
        raise FileNotFoundError(f"no existe la base {ruta_db}")
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        return [
            (str(creada), str(estado))
            for creada, estado in con.execute("SELECT creada_en, estado_mail FROM cotizaciones")
        ]
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):
            return []
        raise
    finally:
        con.close()


def escribir_atomico(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        archivo.write(texto)
    os.replace(temporal, ruta)


def exportar(ruta_db: Path, ruta_salida: Path, fecha: date) -> dict[str, object]:
    estados = [
        estado
        for creada, estado in leer_creaciones(ruta_db)
        if dia_de_negocio(datetime.fromisoformat(creada)) == fecha
    ]
    datos = construir_export(fecha, estados)
    escribir_atomico(
        ruta_salida, json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    return datos


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="exportar_cotizaciones")
    parser.add_argument("--fecha", help="día de negocio AAAA-MM-DD (default: hoy en Argentina)")
    args = parser.parse_args(argv)
    try:
        fecha = date.fromisoformat(args.fecha) if args.fecha else datetime.now(ZONA_NEGOCIO).date()
        ruta_db = cargar_ajustes().ruta_base_datos
        ruta_salida = Path(os.environ.get("EXPORT_COTIZACIONES_RUTA") or RUTA_SALIDA_POR_DEFECTO)
        datos = exportar(ruta_db, ruta_salida, fecha)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"exportar_cotizaciones: {error}", file=sys.stderr)
        return 1
    print(f"export escrito en {ruta_salida}: {datos['total']} cotizaciones del {fecha.isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
