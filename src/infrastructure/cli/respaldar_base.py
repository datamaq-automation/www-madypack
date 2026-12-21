# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/respaldar_base.py
"""Respaldo consistente de la base SQLite.
Uso: ./run.sh respaldar-base [--destino CARPETA] [--conservar N]
                            [--cifrar-para ARCHIVO --destino-cifrado CARPETA]
                            [--cifrar-para ARCHIVO --solo-cifrado]

Decisiones técnicas tomadas aquí:
- Se usa la API de backup de sqlite3 y no una copia del archivo: copiar un archivo en caliente
  puede dejar una copia inconsistente. La API copia páginas bajo un snapshot, aunque la app escriba.
- La copia se escribe en un temporal propio (mkstemp, modo 600), se verifica con integrity_check y
  recién entonces se publica con os.link sobre un nombre final libre. os.link no pisa un archivo
  existente, así que dos respaldos del mismo segundo no se reemplazan en silencio. Nunca queda un
  respaldo a medio escribir con nombre final, y los permisos son 600 desde que se crea.
- Cada respaldo (y cada copia cifrada) tiene al lado un <nombre>.sha256 con el SHA-256 del archivo
  final, en formato de sha256sum: se verifica con `sha256sum -c <nombre>.sha256` desde su carpeta.
  El hash se calcula sobre el archivo ya publicado, así que es el de lo que queda en disco. El
  .sha256 se crea con el mismo esquema (temporal + os.link, sin pisar nada) y con los mismos
  permisos que su archivo. Con --conservar se borra junto con el respaldo que acompaña.
- La salida muestra solo conteos y la ruta del respaldo. Nunca datos personales.
- --conservar N (lo usa el timer diario): después de publicar un respaldo nuevo, deja los N más
  recientes de la carpeta y borra el resto. Se cuenta por cantidad y no por antigüedad: si el
  respaldo falla varios días, los viejos no se borran solos. Nunca se poda si el respaldo nuevo
  falló, y el recién hecho nunca se borra. Solo toca archivos con el nombre que genera este módulo
  (madypack-AAAAMMDD-HHMMSS[-n].db).
- --cifrar-para ARCHIVO --destino-cifrado CARPETA (copia para sacar del servidor): después del
  respaldo, se cifra con age (`age -R ARCHIVO`, ARCHIVO tiene la clave pública; la privada no está
  en el servidor) y se guarda como <nombre>.db.age en CARPETA, modo 640. Se cifra acá y no en
  quien descarga para que el servidor que se lleva la copia nunca pueda leer datos personales: la
  llave de descarga solo ve texto cifrado, que no es secreto y por eso puede ser legible por el
  grupo de esa llave. El respaldo sin cifrar sigue en --destino con modo 600 para restaurar rápido.
  age se invoca sin shell (lista de argumentos). Si el cifrado falla, el respaldo sin cifrar ya
  está hecho, el programa sale con 1 (systemd marca la unidad como fallida) y no se poda nada.
  Con --conservar N también se poda la carpeta de copias cifradas (madypack-...db.age).
- --solo-cifrado (opt-in, decisión del dueño D9, 06/12/2026): el respaldo local queda SOLO cifrado.
  Se respalda y se verifica (integrity_check) en una carpeta temporal privada (modo 700, en el
  directorio temporal del sistema: con PrivateTmp de la unidad systemd la borra igual si el proceso
  muere), se calcula el SHA-256 del respaldo en claro, se cifra con age a <nombre>.db.age (con su
  .sha256) en --destino (o también en --destino-cifrado, si se pasó) y la carpeta temporal se
  borra. En --destino no queda ningún .db. Requiere --cifrar-para. Sin esta opción nada cambia. No
  hay clave privada en el servidor: el programa imprime el SHA-256 del respaldo en claro para que
  quien restaure compruebe que el .age descifra a lo mismo (`age -d -i ... | sha256sum`). El
  --conservar poda las copias .age. Los .db en claro que ya existan en --destino no se tocan.
Alternativas evaluadas: cifrar en quien descarga (ese servidor vería datos en claro); pyrage
(dependencia nueva con hashes que mantener); VACUUM INTO (válido, pero la API de backup da el
mismo resultado sin SQL); copiar el archivo y el WAL por separado (frágil).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.settings.config import RAIZ_REPO, cargar_ajustes

DESTINO_POR_DEFECTO = RAIZ_REPO / "datos" / "respaldos"
_NOMBRE_RESPALDO = re.compile(r"^madypack-(\d{8}-\d{6})(?:-(\d+))?\.db$")
_NOMBRE_CIFRADO = re.compile(r"^madypack-(\d{8}-\d{6})(?:-(\d+))?\.db\.age$")
COMANDO_AGE = "age"
_PLAZO_CIFRADO_SEGUNDOS = 60


class ErrorDeCifrado(Exception):
    """No se pudo cifrar el respaldo. El mensaje nunca incluye datos personales."""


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


def _sha256_de(archivo: Path) -> str:
    digest = hashlib.sha256()
    with archivo.open("rb") as entrada:
        for bloque in iter(lambda: entrada.read(1 << 20), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _escribir_sha256(archivo: Path, modo: int) -> Path:
    """Escribe <archivo>.sha256 al lado de `archivo`, en formato de sha256sum. Igual que los
    respaldos: temporal propio, permisos desde la creación y os.link, que no pisa un archivo que
    ya exista. Devuelve la ruta del .sha256."""
    linea = f"{_sha256_de(archivo)}  {archivo.name}\n".encode()
    descriptor, nombre = tempfile.mkstemp(dir=archivo.parent, prefix=".madypack-", suffix=".tmp")
    temporal = Path(nombre)
    try:
        with os.fdopen(descriptor, "wb") as salida:
            salida.write(linea)
        os.chmod(temporal, modo)
        final = archivo.parent / f"{archivo.name}.sha256"
        try:
            os.link(temporal, final)
        except FileExistsError:
            raise OSError(f"ya existe {final.name}") from None
        return final
    finally:
        temporal.unlink(missing_ok=True)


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
            # El backup copia el encabezado: en una base WAL, la copia quedaría en WAL
            # y abrirla crearía -wal/-shm. Se pasa a DELETE antes de publicarla.
            copia.execute("PRAGMA journal_mode=DELETE")
        with closing(sqlite3.connect(temporal)) as verificar:
            estado = verificar.execute("PRAGMA integrity_check").fetchone()[0]
            if estado != "ok":
                raise sqlite3.DatabaseError(f"integrity_check falló: {estado}")
            cotizaciones = int(verificar.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0])
        os.chmod(temporal, 0o600)
        final = _publicar(temporal, destino, ahora)
    finally:
        temporal.unlink(missing_ok=True)
    _escribir_sha256(final, 0o600)
    return final, cotizaciones


def _ejecutar_age(respaldo: Path, destinatarios: Path, salida: BinaryIO) -> None:
    """Corre age sin shell y deja el resultado cifrado en `salida`. Si age falla, lanza
    ErrorDeCifrado con un mensaje que no trae datos personales."""
    try:
        resultado = subprocess.run(
            [COMANDO_AGE, "-R", str(destinatarios), str(respaldo)],
            stdin=subprocess.DEVNULL,
            stdout=salida,
            stderr=subprocess.PIPE,
            timeout=_PLAZO_CIFRADO_SEGUNDOS,
            check=False,
        )
    except FileNotFoundError:
        raise ErrorDeCifrado("no se encontró el programa age") from None
    except subprocess.TimeoutExpired:
        raise ErrorDeCifrado("age tardó demasiado") from None
    if resultado.returncode != 0:
        detalle = resultado.stderr.decode("utf-8", "replace").strip().splitlines()[:1]
        raise ErrorDeCifrado(
            f"age terminó con código {resultado.returncode}: {(detalle or [''])[0][:200]}"
        )


def cifrar(respaldo: Path, destinatarios: Path, destino: Path) -> Path:
    """Cifra `respaldo` con age para las claves públicas de `destinatarios` y lo publica en la
    carpeta `destino` (que ya tiene que existir: sus permisos los define quien instala) como
    <nombre>.age, modo 640. Devuelve la ruta. Si algo falla no queda nada a medio escribir."""
    if not destinatarios.is_file():
        raise ErrorDeCifrado("no existe el archivo con la clave pública de age")
    if not destino.is_dir():
        raise ErrorDeCifrado("no existe la carpeta de copias cifradas")
    descriptor, nombre = tempfile.mkstemp(dir=destino, prefix=".madypack-", suffix=".tmp")
    temporal = Path(nombre)
    try:
        with os.fdopen(descriptor, "wb") as salida:
            _ejecutar_age(respaldo, destinatarios, salida)
        if temporal.stat().st_size == 0:
            raise ErrorDeCifrado("age no produjo salida")
        os.chmod(temporal, 0o640)
        final = destino / f"{respaldo.name}.age"
        try:
            os.link(temporal, final)
        except FileExistsError:
            raise ErrorDeCifrado("ya existe una copia cifrada con ese nombre") from None
    finally:
        temporal.unlink(missing_ok=True)
    try:
        _escribir_sha256(final, 0o640)
    except OSError:
        final.unlink(missing_ok=True)
        raise ErrorDeCifrado("no se pudo escribir el .sha256 de la copia cifrada") from None
    return final


def respaldar_solo_cifrado(
    origen: Path, destinatarios: Path, carpetas: Sequence[Path], ahora: datetime
) -> tuple[list[Path], int, str]:
    """Respaldo que no deja copia en claro: respalda y verifica en una carpeta temporal privada,
    cifra a cada carpeta de `carpetas` (que se crean si faltan) y borra lo que estaba en claro.
    Devuelve (copias .age, cotizaciones, SHA-256 del respaldo en claro)."""
    if not destinatarios.is_file():
        raise ErrorDeCifrado("no existe el archivo con la clave pública de age")
    for carpeta in carpetas:
        carpeta.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="madypack-claro-") as trabajo:
        os.chmod(trabajo, 0o700)
        claro, cotizaciones = respaldar(origen, Path(trabajo), ahora)
        sha_claro = _sha256_de(claro)
        cifradas = [cifrar(claro, destinatarios, carpeta) for carpeta in carpetas]
    return cifradas, cotizaciones, sha_claro


def conservar_ultimos(
    destino: Path, cantidad: int, patron: re.Pattern[str] = _NOMBRE_RESPALDO
) -> int:
    """Deja en `destino` los `cantidad` respaldos más recientes y borra el resto. Devuelve cuántos
    borró. El orden sale de la fecha del nombre (y del sufijo -n si hubo dos en el mismo segundo),
    no del mtime. `patron` dice qué nombres cuentan como respaldo; el resto no se toca."""
    if cantidad < 1:
        raise ValueError("cantidad debe ser al menos 1")
    respaldos: list[tuple[str, int, Path]] = []
    for ruta in destino.iterdir():
        coincide = patron.match(ruta.name)
        if coincide and ruta.is_file() and not ruta.is_symlink():
            respaldos.append((coincide.group(1), int(coincide.group(2) or 1), ruta))
    respaldos.sort()
    sobrantes = respaldos[:-cantidad]
    for _, _, ruta in sobrantes:
        ruta.unlink()
        sha = ruta.with_name(f"{ruta.name}.sha256")
        if sha.is_file() and not sha.is_symlink():
            sha.unlink()
    return len(sobrantes)


def _cantidad_positiva(texto: str) -> int:
    valor = int(texto)
    if valor < 1:
        raise argparse.ArgumentTypeError("tiene que ser 1 o más")
    return valor


@dataclass(frozen=True, slots=True)
class _Resultado:
    ruta: Path
    cotizaciones: int
    cifrada: Path | None
    borrados: int | None
    borrados_cifrados: int | None
    sha256_claro: str | None = None


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Respaldo consistente de la base SQLite.")
    parser.add_argument(
        "--destino",
        type=Path,
        default=DESTINO_POR_DEFECTO,
        help="carpeta donde se guarda el respaldo",
    )
    parser.add_argument(
        "--conservar",
        type=_cantidad_positiva,
        default=None,
        metavar="N",
        help="después del respaldo, dejar solo los N más recientes de la carpeta",
    )
    parser.add_argument(
        "--cifrar-para",
        type=Path,
        default=None,
        metavar="ARCHIVO",
        help="archivo con la clave pública de age: además del respaldo, genera una copia cifrada",
    )
    parser.add_argument(
        "--destino-cifrado",
        type=Path,
        default=None,
        metavar="CARPETA",
        help="carpeta (ya existente) donde se guarda la copia cifrada; va junto con --cifrar-para",
    )
    parser.add_argument(
        "--solo-cifrado",
        action="store_true",
        help="sin respaldo en claro: --destino recibe solo el .db.age (requiere --cifrar-para)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    if args.solo_cifrado:
        if args.cifrar_para is None:
            parser.error("--solo-cifrado necesita --cifrar-para")
    elif (args.cifrar_para is None) != (args.destino_cifrado is None):
        parser.error("--cifrar-para y --destino-cifrado se usan juntos")
    origen = cargar_ajustes().ruta_base_datos
    try:
        resultado = _respaldar_y_limpiar(args, origen)
    except ErrorDeCifrado as exc:
        # cifrar() solo corre después de respaldar(): el respaldo sin cifrar ya existe.
        hecho = (
            "No quedó ningún respaldo."
            if args.solo_cifrado
            else "El respaldo sin cifrar sí se hizo."
        )
        print(f"No se pudo cifrar el respaldo: {exc}. {hecho}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error) as exc:
        print(f"No se pudo respaldar la base: {type(exc).__name__}", file=sys.stderr)
        return 1
    _informar(resultado, args.conservar)
    return 0


def _respaldar_y_limpiar(args: argparse.Namespace, origen: Path) -> _Resultado:
    if args.solo_cifrado:
        return _respaldar_solo_cifrado(args, origen)
    ruta, cotizaciones = respaldar(origen, args.destino, RelojSistema().ahora())
    cifrada = None
    if args.cifrar_para is not None:
        cifrada = cifrar(ruta, args.cifrar_para, args.destino_cifrado)
    borrados = (
        conservar_ultimos(args.destino, args.conservar) if args.conservar is not None else None
    )
    borrados_cifrados = (
        conservar_ultimos(args.destino_cifrado, args.conservar, _NOMBRE_CIFRADO)
        if cifrada is not None and args.conservar is not None
        else None
    )
    return _Resultado(ruta, cotizaciones, cifrada, borrados, borrados_cifrados)


def _respaldar_solo_cifrado(args: argparse.Namespace, origen: Path) -> _Resultado:
    carpetas = [args.destino] + ([args.destino_cifrado] if args.destino_cifrado else [])
    cifradas, cotizaciones, sha_claro = respaldar_solo_cifrado(
        origen, args.cifrar_para, carpetas, RelojSistema().ahora()
    )
    borrados = (
        conservar_ultimos(args.destino, args.conservar, _NOMBRE_CIFRADO)
        if args.conservar is not None
        else None
    )
    borrados_cifrados = (
        conservar_ultimos(args.destino_cifrado, args.conservar, _NOMBRE_CIFRADO)
        if args.destino_cifrado is not None and args.conservar is not None
        else None
    )
    return _Resultado(cifradas[0], cotizaciones, None, borrados, borrados_cifrados, sha_claro)


def _informar(resultado: _Resultado, conservar: int | None) -> None:
    print(
        f"Respaldo listo: {resultado.ruta} ({resultado.cotizaciones} cotizaciones, integridad ok)."
    )
    if resultado.sha256_claro is not None:
        print(f"Solo cifrado, sin copia en claro. SHA-256 del claro: {resultado.sha256_claro}")
    if resultado.cifrada is not None:
        print(f"Copia cifrada: {resultado.cifrada}")
    if resultado.borrados is not None:
        print(f"Respaldos viejos borrados: {resultado.borrados} (se conservan {conservar}).")
    if resultado.borrados_cifrados is not None:
        cifradas = resultado.borrados_cifrados
        print(f"Copias cifradas viejas borradas: {cifradas} (se conservan {conservar}).")


if __name__ == "__main__":
    raise SystemExit(main())
