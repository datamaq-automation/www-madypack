# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/exportar_cotizaciones.py
"""Comando del export diario agregado de cotizaciones: fecha, total y estado. Sin datos personales.

Uso: python -m infrastructure.cli.exportar_cotizaciones [--fecha AAAA-MM-DD]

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
from typing import Any, Final

from src.domain.cotizaciones.services import canal_de, construir_export, dia_de_ayer, dia_de_negocio
from src.domain.cotizaciones.value_objects import (
    HORAS_SIN_RESPONDER_POR_DEFECTO,
    ZONA_NEGOCIO,
    LineaDeBolsa,
    Seguimiento,
)
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.settings.config import (
    RAIZ_REPO,
    cargar_ajustes,
    leer_variable_entorno,
)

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


Creacion = tuple[str, str, str, str, str, Decimal | None, str, str | None, str]


def leer_creaciones(ruta_db: Path) -> list[Creacion]:
    """(creada_en, estado_mail, fuente, medio, gclid, valor_estimado, estado_comercial,
    primera_respuesta_en, canal_entrada) de cada cotización. Sin `canal_entrada` (base anterior a
    la SPEC 20), la cotización es del formulario.
    Solo lectura: no crea ni modifica la base. Las columnas que una base anterior no tiene
    (origen, valor_estimado, seguimiento) van vacías: fuente, medio y gclid cuentan como directo,
    el valor como ausente y el estado comercial como «nueva» sin primera respuesta."""
    if not ruta_db.is_file():
        raise FileNotFoundError(f"no existe la base {ruta_db}")
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        if not columnas:
            return []
        opcionales = (
            "fuente",
            "medio",
            "gclid",
            "valor_estimado",
            "estado_comercial",
            "primera_respuesta_en",
            "canal_entrada",
        )
        pedidas = ", ".join(c if c in columnas else "NULL" for c in opcionales)
        filas = con.execute(f"SELECT creada_en, estado_mail, {pedidas} FROM cotizaciones")
        return [_normalizar_fila(*fila) for fila in filas.fetchall()]
    finally:
        con.close()


def leer_lineas_de_bolsa(ruta_db: Path, fecha: date) -> list[LineaDeBolsa]:
    """Tipos de bolsa pedidos ese día de negocio, por canal de atribución (v9). Solo lectura.
    Una cotización guarda sus líneas en `bolsas` (JSON). Una fila anterior a esa columna tiene una
    sola línea en `papel`, `manija`, `tamano` y `cantidad`. Sin datos personales: solo conteos."""
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        if not columnas:
            return []
        pedidas = [
            c
            for c in (
                "creada_en",
                "fuente",
                "medio",
                "gclid",
                "bolsas",
                "papel",
                "manija",
                "tamano",
                "cantidad",
            )
            if c in columnas
        ]
        filas = con.execute(f"SELECT {', '.join(pedidas)} FROM cotizaciones").fetchall()
    finally:
        con.close()
    lineas: list[LineaDeBolsa] = []
    for fila in filas:
        datos = dict(zip(pedidas, fila, strict=True))
        if dia_de_negocio(datetime.fromisoformat(str(datos["creada_en"]))) == fecha:
            lineas.extend(_lineas_de_una_cotizacion(datos))
    return lineas


def _lineas_de_una_cotizacion(datos: dict[str, object]) -> list[LineaDeBolsa]:
    canal = canal_de(
        str(datos.get("fuente") or ""), str(datos.get("medio") or ""), str(datos.get("gclid") or "")
    )
    pedido = _pedido_de_bolsas(datos) if datos.get("bolsas") else _pedido_anterior(datos)
    return [(canal, papel, manija, medida, unidades) for papel, manija, medida, unidades in pedido]


def _pedido_de_bolsas(datos: dict[str, object]) -> list[tuple[str, str, str, int]]:
    """Líneas de la columna `bolsas` (JSON): papel, manija, medida y cantidad de cada una."""
    return [
        (
            str(linea.get("papel", "")),
            str(linea.get("manija", "")),
            str(linea.get("medida", "")),
            _entero(linea.get("cantidad", 0)),
        )
        for linea in json.loads(str(datos["bolsas"]))
    ]


def _pedido_anterior(datos: dict[str, object]) -> list[tuple[str, str, str, int]]:
    """Una base anterior a `bolsas`: una sola línea, en `papel`, `manija`, `tamano` y `cantidad`."""
    return [
        (
            str(datos.get("papel") or ""),
            str(datos.get("manija") or ""),
            str(datos.get("tamano") or ""),
            _entero(datos.get("cantidad") or 0),
        )
    ]


def _entero(valor: object) -> int:
    return int(str(valor))


def leer_clics_whatsapp(ruta_db: Path, fecha: date) -> dict[str, int]:
    """Clics a WhatsApp de ese día de negocio, por canal de atribución (SPEC 20). Solo lectura.
    Una base anterior, sin la tabla `clics_whatsapp`, no tiene clics: vacío (todos en 0)."""
    con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True)
    try:
        hay = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'clics_whatsapp'"
        ).fetchone()
        if hay is None:
            return {}
        filas = con.execute(
            "SELECT canal, cantidad FROM clics_whatsapp WHERE dia = ?", (fecha.isoformat(),)
        )
        return {str(canal): int(cantidad) for canal, cantidad in filas.fetchall()}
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
    ruta_db: Path,
    directorio: Path,
    fecha: date,
    grupo: str | None = None,
    ahora: datetime | None = None,
    horas_sin_responder: int = HORAS_SIN_RESPONDER_POR_DEFECTO,
) -> tuple[Path, dict[str, object]]:
    """Escribe <directorio>/AAAA-MM-DD.json y devuelve (ruta, datos).

    Si hay grupo, el archivo lo lleva. Un grupo inexistente falla antes de leer o escribir.
    """
    gid = resolver_grupo(grupo)
    del_dia = [
        fila
        for fila in leer_creaciones(ruta_db)
        if dia_de_negocio(datetime.fromisoformat(fila[0])) == fecha
    ]
    filas = [
        (estado, canal_de(fuente, medio, gclid), valor)
        for _, estado, fuente, medio, gclid, valor, _, _, _ in del_dia
    ]
    seguimiento = [
        Seguimiento(
            comercial,
            datetime.fromisoformat(creada),
            None if primera is None else datetime.fromisoformat(primera),
        )
        for creada, _, _, _, _, _, comercial, primera, _ in del_dia
    ]
    datos = construir_export(
        fecha,
        filas,
        leer_rechazos(ruta_db, fecha),
        seguimiento,
        ahora if ahora is not None else RelojSistema().ahora(),
        horas_sin_responder,
        canales_entrada=[fila[8] for fila in del_dia],
        clics_whatsapp=leer_clics_whatsapp(ruta_db, fecha),
        tipos_de_bolsa=leer_lineas_de_bolsa(ruta_db, fecha),
    )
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
    parser.add_argument(
        "--horas-sin-responder",
        type=int,
        default=HORAS_SIN_RESPONDER_POR_DEFECTO,
        help="una cotización «nueva» sin primera respuesta pasada esta cantidad de horas cuenta "
        "en sin_responder (default: 24)",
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
        directorio = resolver_directorio(leer_variable_entorno("EXPORT_COTIZACIONES_RUTA"))
        grupo = leer_variable_entorno("EXPORT_COTIZACIONES_GRUPO")
        ruta, datos = exportar(ruta_db, directorio, fecha, grupo, ahora, args.horas_sin_responder)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"exportar_cotizaciones: {error}", file=sys.stderr)
        return 1
    print(f"export escrito en {ruta}: {datos['total']} cotizaciones del {fecha.isoformat()}")
    return 0


def _texto(valor: object, por_defecto: str = "") -> str:
    return str(valor or por_defecto)


def _normalizar_fila(
    creada: Any,
    estado: Any,
    fuente: Any,
    medio: Any,
    gclid: Any,
    valor: Any,
    comercial: Any,
    primera: Any,
    canal_entrada: Any,
) -> Creacion:
    return (
        str(creada),
        str(estado),
        _texto(fuente),
        _texto(medio),
        _texto(gclid),
        None if valor is None else Decimal(valor),
        _texto(comercial, "nueva"),
        None if primera is None else str(primera),
        _texto(canal_entrada, "formulario"),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
