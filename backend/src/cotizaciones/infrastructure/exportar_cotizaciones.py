"""Comando del export diario agregado de cotizaciones: fecha, total y estado. Sin datos personales.

Uso: python -m cotizaciones.infrastructure.exportar_cotizaciones [--fecha AAAA-MM-DD]

Escribe un archivo por día de negocio: <directorio>/AAAA-MM-DD.json, para tener historial.

Variables:
  RUTA_BASE_DATOS           base SQLite (default: datos/madypack.db).
  EXPORT_COTIZACIONES_RUTA  directorio de salida, o un archivo cuya carpeta se usa
                            (default: datos/exportes).
  EXPORT_COTIZACIONES_GRUPO grupo del archivo. Vacío: no cambia. Inexistente: falla sin escribir.

Lee la base en solo lectura y escribe el JSON de forma atómica, con permisos 0640.
Es idempotente por fecha: con los mismos datos, el archivo de ese día es idéntico byte a byte.
La programación diaria la define DevOps.
"""

from __future__ import annotations

import argparse
import grp
import json
import os
import sqlite3
import sys
import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final

from cotizaciones.domain.canales import canal_de
from cotizaciones.domain.exportes import (
    ZONA_NEGOCIO,
    construir_export,
    dia_de_ayer,
    dia_de_negocio,
)
from cotizaciones.infrastructure.config import RAIZ_REPO, cargar_ajustes

DIRECTORIO_SALIDA_POR_DEFECTO = RAIZ_REPO / "datos" / "exportes"


def resolver_directorio(valor: str | None) -> Path:
    """Carpeta existente: esa. Ruta con extensión .json: su carpeta. Cualquier otra: es carpeta."""
    if not valor:
        return DIRECTORIO_SALIDA_POR_DEFECTO
    ruta = Path(valor)
    if ruta.is_dir() or ruta.suffix != ".json":
        return ruta
    return ruta.parent


def nombre_del_dia(fecha: date) -> str:
    return f"{fecha.isoformat()}.json"


def leer_creaciones(ruta_db: Path) -> list[tuple[str, str, str, str, str, Decimal | None]]:
    """(creada_en, estado_mail, fuente, medio, gclid, valor_estimado) de cada cotización.
    Solo lectura: no crea ni modifica la base. Las columnas que una base anterior no tiene
    (origen, valor_estimado) van vacías: fuente, medio y gclid cuentan como directo y el
    valor como ausente."""
    if not ruta_db.is_file():
        raise FileNotFoundError(f"no existe la base {ruta_db}")
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        if not columnas:
            return []
        opcionales = ("fuente", "medio", "gclid", "valor_estimado")
        pedidas = ", ".join(c if c in columnas else "NULL" for c in opcionales)
        filas = con.execute(f"SELECT creada_en, estado_mail, {pedidas} FROM cotizaciones")
        return [
            (
                str(creada),
                str(estado),
                str(fuente or ""),
                str(medio or ""),
                str(gclid or ""),
                None if valor is None else Decimal(valor),
            )
            for creada, estado, fuente, medio, gclid, valor in filas.fetchall()
        ]
    finally:
        con.close()


def leer_rechazos(ruta_db: Path, fecha: date) -> dict[str, int]:
    """Envíos descartados ese día de negocio, por motivo. Solo lectura. Una base anterior, sin la
    tabla `rechazos`, no tiene conteo: vacío (todos en 0)."""
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        hay = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'rechazos'"
        ).fetchone()
        if hay is None:
            return {}
        filas = con.execute(
            "SELECT motivo, cantidad FROM rechazos WHERE dia = ?", (fecha.isoformat(),)
        )
        return {str(motivo): int(cantidad) for motivo, cantidad in filas.fetchall()}
    finally:
        con.close()


MODO_ARCHIVO: Final = 0o640


def resolver_grupo(nombre: str | None) -> int | None:
    """GID del grupo `nombre`. Vacío o ausente: None (no se cambia el grupo). Inexistente: error."""
    if not nombre:
        return None
    try:
        return grp.getgrnam(nombre).gr_gid
    except KeyError as error:
        raise ValueError(f"el grupo {nombre!r} no existe en el sistema") from error


def escribir_atomico(ruta: Path, texto: str, gid: int | None = None) -> None:
    """Escribe en un temporal propio de esta corrida, le pone grupo y modo, y recién después lo
    reemplaza sobre `ruta`. El temporal tiene nombre único (mkstemp): dos escrituras del mismo día
    no comparten archivo. Si algo falla, el temporal se borra: no quedan archivos a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    descriptor, nombre = tempfile.mkstemp(dir=ruta.parent, prefix=f".{ruta.name}.", suffix=".tmp")
    temporal = Path(nombre)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            archivo.write(texto)
        if gid is not None:
            os.chown(temporal, -1, gid)
        os.chmod(temporal, MODO_ARCHIVO)
        os.replace(temporal, ruta)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise


def exportar(
    ruta_db: Path, directorio: Path, fecha: date, grupo: str | None = None
) -> tuple[Path, dict[str, object]]:
    """Escribe <directorio>/AAAA-MM-DD.json y devuelve (ruta, datos).

    Si hay grupo, el archivo lo lleva. Un grupo inexistente falla antes de leer o escribir.
    """
    gid = resolver_grupo(grupo)
    filas = [
        (estado, canal_de(fuente, medio, gclid), valor)
        for creada, estado, fuente, medio, gclid, valor in leer_creaciones(ruta_db)
        if dia_de_negocio(datetime.fromisoformat(creada)) == fecha
    ]
    datos = construir_export(fecha, filas, leer_rechazos(ruta_db, fecha))
    ruta = directorio / nombre_del_dia(fecha)
    escribir_atomico(
        ruta, json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True) + "\n", gid
    )
    return ruta, datos


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="exportar_cotizaciones")
    dia = parser.add_mutually_exclusive_group()
    dia.add_argument("--fecha", help="día de negocio AAAA-MM-DD (default: hoy en Argentina)")
    dia.add_argument(
        "--ayer",
        action="store_true",
        help="el día de negocio anterior a hoy (lo usa el timer diario de las 06:00)",
    )
    args = parser.parse_args(argv)
    try:
        ahora = datetime.now(ZONA_NEGOCIO)
        if args.fecha:
            fecha = date.fromisoformat(args.fecha)
        elif args.ayer:
            fecha = dia_de_ayer(ahora)
        else:
            fecha = ahora.date()
        ruta_db = cargar_ajustes().ruta_base_datos
        directorio = resolver_directorio(os.environ.get("EXPORT_COTIZACIONES_RUTA"))
        grupo = os.environ.get("EXPORT_COTIZACIONES_GRUPO")
        ruta, datos = exportar(ruta_db, directorio, fecha, grupo)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"exportar_cotizaciones: {error}", file=sys.stderr)
        return 1
    print(f"export escrito en {ruta}: {datos['total']} cotizaciones del {fecha.isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
