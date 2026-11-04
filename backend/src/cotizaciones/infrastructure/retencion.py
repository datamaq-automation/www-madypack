"""Borrado por retención: cotizaciones con más de N meses, en la base, los exportes y los respaldos.

Uso: python -m cotizaciones.infrastructure.retencion [--simular] [--db RUTA] [--exportes CARPETA]
     [--respaldos CARPETA] [--ahora ISO]

Es un comando explícito: no corre al importar el módulo ni al arrancar la app. Con --simular solo
cuenta lo que borraría y no toca nada. La salida son conteos y rutas, nunca datos personales.

Decisiones técnicas (la política de retención la define el dueño; el plazo viene de
RETENCION_COTIZACIONES_MESES):
- Base: se borran las filas con creada_en anterior al corte. Después se pasan las páginas libres
  (secure_delete) y se trunca el -wal, para que el dato no quede en el archivo.
- Exportes diarios: se borra el AAAA-MM-DD.json de los días anteriores al día del corte.
- Respaldos: se borra cada respaldo cuya fecha de toma es anterior al corte. Un respaldo tomado
  después del corte puede seguir teniendo filas ya vencidas hasta que él mismo venza.
"""

from __future__ import annotations

import argparse
import calendar
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from cotizaciones.infrastructure.config import cargar_ajustes
from cotizaciones.infrastructure.exportar_cotizaciones import DIRECTORIO_SALIDA_POR_DEFECTO
from cotizaciones.infrastructure.reloj import RelojSistema
from cotizaciones.infrastructure.respaldar_base import DESTINO_POR_DEFECTO


@dataclass(frozen=True, slots=True)
class Resumen:
    corte: datetime
    cotizaciones: int
    exportes: int
    respaldos: int
    simulado: bool


def restar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` menos `meses` calendario. Si el día no existe en el mes destino, cae al último."""
    total = momento.year * 12 + (momento.month - 1) - meses
    anio, mes_base = divmod(total, 12)
    mes = mes_base + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    return momento.replace(year=anio, month=mes, day=dia)


def _utc(momento: datetime) -> datetime:
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)


def borrar_cotizaciones(ruta_db: Path, corte: datetime, simular: bool) -> int:
    """Cantidad de cotizaciones con creada_en anterior al corte. Las borra salvo que `simular`."""
    if simular:
        con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    else:
        con = sqlite3.connect(ruta_db, timeout=10)
    try:
        filas = con.execute("SELECT id, creada_en FROM cotizaciones").fetchall()
        ids = [id_ for id_, creada_en in filas if _utc(datetime.fromisoformat(creada_en)) < corte]
        if simular or not ids:
            return len(ids)
        con.execute("PRAGMA secure_delete = ON")
        with con:
            con.executemany("DELETE FROM cotizaciones WHERE id = ?", [(i,) for i in ids])
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return len(ids)
    finally:
        con.close()


def borrar_exportes(carpeta: Path, corte: datetime, simular: bool) -> int:
    """Exportes AAAA-MM-DD.json de días anteriores al día del corte."""
    if not carpeta.is_dir():
        return 0
    contador = 0
    for ruta in sorted(carpeta.glob("*.json")):
        try:
            dia = date.fromisoformat(ruta.stem)
        except ValueError:
            continue
        if dia < corte.date():
            contador += 1
            if not simular:
                ruta.unlink()
    return contador


def borrar_respaldos(carpeta: Path, corte: datetime, simular: bool) -> int:
    """Respaldos madypack-AAAAMMDD-HHMMSS[-n].db tomados antes del corte (hora UTC)."""
    if not carpeta.is_dir():
        return 0
    contador = 0
    for ruta in sorted(carpeta.glob("madypack-*.db")):
        marca = ruta.name.removeprefix("madypack-")[:15]
        try:
            tomado = datetime.strptime(marca, "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
        except ValueError:
            continue
        if tomado < corte:
            contador += 1
            if not simular:
                ruta.unlink()
    return contador


def aplicar_retencion(
    ruta_db: Path,
    carpeta_exportes: Path,
    carpeta_respaldos: Path,
    meses: int,
    ahora: datetime,
    simular: bool,
) -> Resumen:
    corte = restar_meses(_utc(ahora), meses)
    return Resumen(
        corte=corte,
        cotizaciones=borrar_cotizaciones(ruta_db, corte, simular),
        exportes=borrar_exportes(carpeta_exportes, corte, simular),
        respaldos=borrar_respaldos(carpeta_respaldos, corte, simular),
        simulado=simular,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Borra lo que venció el plazo de retención.")
    parser.add_argument("--simular", action="store_true", help="cuenta sin borrar nada")
    parser.add_argument(
        "--db", type=Path, default=None, help="base SQLite (default: la configurada)"
    )
    parser.add_argument("--exportes", type=Path, default=DIRECTORIO_SALIDA_POR_DEFECTO)
    parser.add_argument("--respaldos", type=Path, default=DESTINO_POR_DEFECTO)
    parser.add_argument(
        "--ahora", type=datetime.fromisoformat, default=None, help="ISO, para pruebas"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ajustes = cargar_ajustes()
    ruta_db = args.db if args.db is not None else ajustes.ruta_base_datos
    if not ruta_db.is_file():
        print(f"no existe la base: {ruta_db}")
        return 1
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    resumen = aplicar_retencion(
        ruta_db,
        args.exportes,
        args.respaldos,
        ajustes.retencion_cotizaciones_meses,
        ahora,
        args.simular,
    )
    verbo = "se borrarían" if resumen.simulado else "borradas"
    print(f"corte (UTC): {resumen.corte.isoformat()}")
    print(f"cotizaciones {verbo}: {resumen.cotizaciones}")
    print(f"exportes {verbo}: {resumen.exportes}")
    print(f"respaldos {verbo}: {resumen.respaldos}")
    if resumen.simulado:
        print("simulación: no se borró nada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
