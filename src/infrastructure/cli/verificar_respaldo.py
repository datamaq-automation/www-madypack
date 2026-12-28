# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/verificar_respaldo.py
"""Prueba de restauración de un respaldo de la base (ISO 27001 A.8.13; Issue #231).

Uso: python -m infrastructure.cli.verificar_respaldo RESPALDO [--identidad ARCHIVO]
     [--base RUTA] [--edad-maxima-horas N]

RESPALDO es un `madypack-AAAAMMDD-HHMMSS.db` o su copia cifrada `.db.age`. Para una `.age` hace
falta `--identidad` (el archivo con la clave PRIVADA de age): se usa en la máquina de quien
prueba, nunca se guarda ni se imprime, y no tiene que estar en el servidor de producción.

Qué hace, todo en una carpeta temporal (modo 700) que se borra al terminar. No toca producción:
1. Descifra (si es `.age`) y restaura el respaldo con la API de backup de sqlite3.
2. `PRAGMA integrity_check` sobre la copia restaurada.
3. Comprueba que existen las tablas `cotizaciones`, `intentos` y `rechazos` y que se pueden leer.
4. Informa cantidad de filas, fecha de la cotización más reciente, antigüedad del respaldo (por su
   nombre) y las columnas que le faltan respecto del esquema actual (un respaldo viejo se migra
   solo al abrirlo con la app; no es un error).
5. Con `--base` compara contra la base viva (solo lectura): cuántas cotizaciones tiene de más.
6. Con `--edad-maxima-horas` falla si el respaldo es más viejo que ese plazo.

Sale con 0 si todo está bien y con 1 si no. La salida son conteos y fechas: nunca datos personales.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import subprocess
import tempfile
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.cli.respaldar_base import COMANDO_AGE
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

TABLAS = ("cotizaciones", "intentos", "rechazos")
_NOMBRE = re.compile(r"^madypack-(\d{8}-\d{6})(?:-\d+)?\.db(?:\.age)?$")
_PLAZO_DESCIFRADO_SEGUNDOS = 60


class ErrorDeRestauracion(Exception):
    """La restauración falló. El mensaje nunca incluye datos personales."""


@dataclass(frozen=True, slots=True)
class Informe:
    integridad: str
    filas: int
    mas_reciente: str | None
    edad_horas: float | None
    columnas_faltantes: tuple[str, ...]
    diferencia_con_base: int | None
    problemas: tuple[str, ...] = field(default_factory=tuple)

    @property
    def correcto(self) -> bool:
        return not self.problemas


def tomado_en(ruta: Path) -> datetime | None:
    """Momento (UTC) en que se tomó el respaldo, según su nombre; None si no sigue el patrón."""
    coincide = _NOMBRE.match(ruta.name)
    if coincide is None:
        return None
    return datetime.strptime(coincide.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=UTC)


def _descifrar(cifrado: Path, identidad: Path, salida: Path) -> None:
    try:
        resultado = subprocess.run(
            [COMANDO_AGE, "-d", "-i", str(identidad), "-o", str(salida), str(cifrado)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_PLAZO_DESCIFRADO_SEGUNDOS,
            check=False,
        )
    except FileNotFoundError:
        raise ErrorDeRestauracion("no se encontró el programa age") from None
    except subprocess.TimeoutExpired:
        raise ErrorDeRestauracion("age tardó demasiado") from None
    if resultado.returncode != 0:
        raise ErrorDeRestauracion(f"age no pudo descifrar (código {resultado.returncode})")


def _columnas(con: sqlite3.Connection, tabla: str) -> set[str]:
    return {fila[1] for fila in con.execute(f"PRAGMA table_info({tabla})")}


def _columnas_actuales(carpeta: Path) -> set[str]:
    """Columnas de `cotizaciones` en el esquema actual: se crea una base vacía y se lee."""
    ruta = carpeta / "esquema.db"
    RepositorioSQLite(ruta)
    with closing(sqlite3.connect(ruta)) as con:
        return _columnas(con, "cotizaciones")


def _contar_vivas(base: Path) -> int:
    with closing(sqlite3.connect(f"{base.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
        return int(con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0])


def verificar(
    respaldo: Path,
    identidad: Path | None,
    base_viva: Path | None,
    edad_maxima_horas: float | None,
    ahora: datetime,
) -> Informe:
    """Restaura `respaldo` en una carpeta temporal y lo comprueba. Levanta ErrorDeRestauracion si
    no se puede ni abrir; el resto de los fallos van en `Informe.problemas`."""
    if not respaldo.is_file():
        raise ErrorDeRestauracion("no existe el archivo de respaldo")
    with tempfile.TemporaryDirectory(prefix="verificar-respaldo-") as carpeta_texto:
        carpeta = Path(carpeta_texto)
        carpeta.chmod(0o700)
        origen = _origen(respaldo, identidad, carpeta)
        restaurada = carpeta / "restaurada.db"
        _restaurar(origen, restaurada)
        problemas: list[str] = []
        integridad, filas, reciente, faltantes = _revisar(restaurada, carpeta, problemas)
        momento = tomado_en(respaldo)
        edad = (ahora - momento).total_seconds() / 3600 if momento is not None else None
        if edad_maxima_horas is not None and (edad is None or edad > edad_maxima_horas):
            problemas.append("el respaldo es más viejo que el plazo permitido")
        diferencia = None
        if base_viva is not None:
            diferencia = _contar_vivas(base_viva) - filas
    return Informe(integridad, filas, reciente, edad, faltantes, diferencia, tuple(problemas))


def _origen(respaldo: Path, identidad: Path | None, carpeta: Path) -> Path:
    """La copia en claro, o la descifrada a la carpeta temporal si es .age."""
    if respaldo.suffix != ".age":
        return respaldo
    if identidad is None:
        raise ErrorDeRestauracion("una copia .age necesita --identidad")
    origen = carpeta / "descifrado.db"
    _descifrar(respaldo, identidad, origen)
    return origen


def _restaurar(origen: Path, restaurada: Path) -> None:
    try:
        with (
            closing(sqlite3.connect(f"{origen.as_uri()}?mode=ro", uri=True)) as fuente,
            closing(sqlite3.connect(restaurada)) as destino,
        ):
            fuente.backup(destino)
    except sqlite3.DatabaseError as error:
        raise ErrorDeRestauracion(f"no se pudo abrir el respaldo: {error}") from None


def _revisar(
    restaurada: Path, carpeta: Path, problemas: list[str]
) -> tuple[str, int, str | None, tuple[str, ...]]:
    """Integridad, cotizaciones, la más reciente y columnas que faltan. Fallos a `problemas`."""
    with closing(sqlite3.connect(restaurada)) as con:
        integridad = str(con.execute("PRAGMA integrity_check").fetchone()[0])
        if integridad != "ok":
            problemas.append("integrity_check no dio ok")
        existentes = {
            f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        faltan = [t for t in TABLAS if t not in existentes]
        if faltan:
            problemas.append("faltan tablas: " + ", ".join(faltan))
        filas, reciente = 0, None
        faltantes: tuple[str, ...] = ()
        if "cotizaciones" in existentes:
            filas, reciente = con.execute(
                "SELECT COUNT(*), MAX(creada_en) FROM cotizaciones"
            ).fetchone()
            faltantes = tuple(sorted(_columnas_actuales(carpeta) - _columnas(con, "cotizaciones")))
    return integridad, filas, reciente, faltantes


def _imprimir(informe: Informe) -> None:
    print(f"integridad: {informe.integridad}")
    print(f"cotizaciones restauradas: {informe.filas}")
    print(f"cotización más reciente: {informe.mas_reciente or 'ninguna'}")
    if informe.edad_horas is not None:
        print(f"antigüedad del respaldo (horas): {informe.edad_horas:.1f}")
    if informe.columnas_faltantes:
        print(f"columnas que el esquema actual agrega: {len(informe.columnas_faltantes)}")
    if informe.diferencia_con_base is not None:
        print(
            f"cotizaciones de la base viva que el respaldo no tiene: {informe.diferencia_con_base}"
        )
    for problema in informe.problemas:
        print(f"PROBLEMA: {problema}")
    print("RESTAURACIÓN CORRECTA" if informe.correcto else "RESTAURACIÓN CON PROBLEMAS")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prueba de restauración de un respaldo.")
    parser.add_argument("respaldo", type=Path, help="madypack-....db o madypack-....db.age")
    parser.add_argument("--identidad", type=Path, default=None, help="clave privada de age")
    parser.add_argument("--base", type=Path, default=None, help="base viva, para comparar")
    parser.add_argument("--edad-maxima-horas", type=float, default=None)
    parser.add_argument("--ahora", type=datetime.fromisoformat, default=None, help="solo pruebas")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    try:
        informe = verificar(args.respaldo, args.identidad, args.base, args.edad_maxima_horas, ahora)
    except ErrorDeRestauracion as error:
        print(f"RESTAURACIÓN FALLIDA: {error}")
        return 1
    _imprimir(informe)
    return 0 if informe.correcto else 1


if __name__ == "__main__":
    raise SystemExit(main())
