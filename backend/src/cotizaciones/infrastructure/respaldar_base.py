"""Respaldo consistente de la base SQLite. Uso: ./run.sh respaldar-base [--destino CARPETA]

Decisiones técnicas tomadas aquí:
- Se usa la API de backup de sqlite3 y no una copia del archivo: copiar un archivo en caliente
  puede dejar una copia inconsistente. La API copia páginas bajo un snapshot, aunque la app escriba.
- La copia se escribe en un temporal con O_EXCL y modo 600, se verifica con integrity_check y recién
  entonces se publica con os.replace. Así nunca queda un respaldo a medio escribir con nombre final,
  y los permisos son 600 desde que se crea.
- La salida muestra solo conteos y la ruta del respaldo. Nunca datos personales.
Alternativas evaluadas: VACUUM INTO (válido, pero la API de backup da el mismo resultado sin SQL);
copiar el archivo y el WAL por separado (frágil).
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path

from cotizaciones.infrastructure.config import RAIZ_REPO, cargar_ajustes
from cotizaciones.infrastructure.reloj import RelojSistema

DESTINO_POR_DEFECTO = RAIZ_REPO / "datos" / "respaldos"


def _nombre_libre(carpeta: Path, ahora: datetime) -> Path:
    base = f"madypack-{ahora:%Y%m%d-%H%M%S}"
    candidato = carpeta / f"{base}.db"
    n = 2
    while candidato.exists():
        candidato = carpeta / f"{base}-{n}.db"
        n += 1
    return candidato


def respaldar(origen: Path, destino: Path, ahora: datetime) -> tuple[Path, int]:
    """Copia consistente de `origen` en `destino` (carpeta). Devuelve (ruta final, cotizaciones)."""
    if not origen.is_file():
        raise FileNotFoundError(f"no existe la base: {origen}")
    destino.mkdir(parents=True, exist_ok=True, mode=0o700)
    final = _nombre_libre(destino, ahora)
    temporal = final.with_name(f".{final.name}.tmp")

    # O_EXCL: falla si el temporal ya existe. Modo 600 desde la creación.
    descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(descriptor)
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
        os.replace(temporal, final)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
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
