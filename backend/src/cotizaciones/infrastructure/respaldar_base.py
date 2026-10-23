"""Respaldo consistente de la base SQLite. Uso: ./run.sh respaldar-base [--destino CARPETA]

Decisiones técnicas tomadas aquí:
- Se usa la API de backup de sqlite3 y no una copia del archivo: copiar un archivo en caliente
  puede dejar una copia inconsistente. La API copia páginas bajo un snapshot, aunque la app escriba.
- La copia se escribe en un temporal propio (mkstemp, modo 600), se verifica con integrity_check y
  recién entonces se publica con os.link sobre un nombre final libre. os.link no pisa un archivo
  existente, así que dos respaldos del mismo segundo no se reemplazan en silencio. Nunca queda un
  respaldo a medio escribir con nombre final, y los permisos son 600 desde que se crea.
- La salida muestra solo conteos y la ruta del respaldo. Nunca datos personales.
Alternativas evaluadas: VACUUM INTO (válido, pero la API de backup da el mismo resultado sin SQL);
copiar el archivo y el WAL por separado (frágil).
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path

from cotizaciones.infrastructure.config import RAIZ_REPO, cargar_ajustes
from cotizaciones.infrastructure.reloj import RelojSistema

DESTINO_POR_DEFECTO = RAIZ_REPO / "datos" / "respaldos"


def _publicar(temporal: Path, destino: Path, ahora: datetime) -> Path:
    """Da al temporal un nombre final libre. os.link falla si el nombre ya existe, así que la
    comprobación y la reserva son una sola operación: dos respaldos del mismo segundo no pueden
    quedarse con el mismo nombre ni pisarse. El temporal sigue existiendo; lo borra el llamador."""
    base = f"madypack-{ahora:%Y%m%d-%H%M%S}"
    n = 1
    while True:
        candidato = destino / (f"{base}.db" if n == 1 else f"{base}-{n}.db")
        try:
            os.link(temporal, candidato)
        except FileExistsError:
            n += 1
            continue
        return candidato


def respaldar(origen: Path, destino: Path, ahora: datetime) -> tuple[Path, int]:
    """Copia consistente de `origen` en `destino` (carpeta). Devuelve (ruta final, cotizaciones)."""
    if not origen.is_file():
        raise FileNotFoundError(f"no existe la base: {origen}")
    destino.mkdir(parents=True, exist_ok=True, mode=0o700)

    # mkstemp: nombre único y modo 600 desde la creación. Nadie más usa este temporal.
    descriptor, nombre = tempfile.mkstemp(dir=destino, prefix=".madypack-", suffix=".tmp")
    os.close(descriptor)
    temporal = Path(nombre)
    try:
        with (
            closing(sqlite3.connect(f"file:{origen}?mode=ro", uri=True, timeout=10)) as fuente,
            closing(sqlite3.connect(temporal)) as copia,
        ):
            fuente.backup(copia)
        with closing(sqlite3.connect(temporal)) as verificar:
            estado = verificar.execute("PRAGMA integrity_check").fetchone()[0]
            if estado != "ok":
                raise sqlite3.DatabaseError(f"integrity_check falló: {estado}")
            cotizaciones = int(verificar.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0])
        os.chmod(temporal, 0o600)
        final = _publicar(temporal, destino, ahora)
    finally:
        temporal.unlink(missing_ok=True)
    return final, cotizaciones


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Respaldo consistente de la base SQLite.")
    parser.add_argument(
        "--destino",
        type=Path,
        default=DESTINO_POR_DEFECTO,
        help="carpeta donde se guarda el respaldo",
    )
    args = parser.parse_args(argv)
    origen = cargar_ajustes().ruta_base_datos
    try:
        ruta, cotizaciones = respaldar(origen, args.destino, RelojSistema().ahora())
    except (OSError, sqlite3.Error) as exc:
        print(f"No se pudo respaldar la base: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"Respaldo listo: {ruta} ({cotizaciones} cotizaciones, integridad ok).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
