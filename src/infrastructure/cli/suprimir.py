# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/suprimir.py
"""Supresión de los datos de una persona a pedido (Ley 25.326, derecho de supresión).

Uso: python -m src.infrastructure.cli.suprimir [--email DIRECCION] [--cotizacion N ...]
     [--celular NUMERO] [--conversacion ID ...] [--confirmar]
     [--db RUTA] [--respaldos CARPETA] [--ahora ISO]

Por defecto SIMULA: cuenta (abre la base en solo lectura) y no toca nada. Borra solo con
--confirmar. Hace falta al menos un dato, y ninguno puede ir vacío: hay consultas sin e-mail, y un
e-mail vacío las borraría a todas.

Qué borra, con secure_delete y el -wal truncado (el dato no queda en el archivo):
- TODAS las cotizaciones cuyo e-mail coincide (sin distinguir mayúsculas ni espacios en los bordes).
- Las cotizaciones indicadas con --cotizacion (el número que lleva el correo interno).
- Lo que la base guarda de la copia de esas cotizaciones en Chatwoot (sesión `form-<id>`).
- Lo que guarda de cada conversación indicada con --conversacion (id de Chatwoot o de sesión). Hace
  falta indicarla porque la base no vincula una conversación del asistente con un e-mail.
- Deja constancia sin datos personales: una fila en `supresiones` con la fecha y las cantidades.

Lo que solo muestra, para revisar y repetir con --cotizacion (puede ser otra persona):
- Las cotizaciones cuyo celular termina en los mismos 8 dígitos que --celular.
- Las que nombran el e-mail en el texto libre: un anuncio puede traer dos direcciones.

Lo que NO hace, y hay que hacer a mano (ver docs/guias/supresion-a-pedido.md): borrar el contacto en
Chatwoot (el comando lo avisa), los correos de las casillas de MadyPack y los respaldos ya tomados,
que conservan la fila hasta que vencen. Los mensajes no entendidos del asistente se guardan
enmascarados y sin id: no se pueden atribuir a nadie y vencen a los 12 meses.
La salida son conteos y números de conversación: nunca imprime el e-mail ni otros datos.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.cli.respaldar_base import DESTINO_POR_DEFECTO
from src.infrastructure.settings.config import cargar_ajustes
from src.infrastructure.sqlite.repositories.chatwoot import suprimir_conversaciones

_TABLA_CONSTANCIA = (
    "CREATE TABLE IF NOT EXISTS supresiones ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, suprimida_en TEXT NOT NULL, "
    "cotizaciones INTEGER NOT NULL, asistente INTEGER NOT NULL DEFAULT 0)"
)


@dataclass(frozen=True, slots=True)
class ResultadoSupresion:
    cotizaciones: int
    respaldos_con_copia: int
    simulado: bool
    asistente: int = 0
    conversaciones_chatwoot: tuple[str, ...] = ()
    a_revisar: tuple[int, ...] = ()
    inexistentes: tuple[int, ...] = ()


def _normalizar(email: str) -> str:
    return email.strip().lower()


_DIGITOS_CELULAR = 8  # sin prefijos: +54 9 11, 011 y 15 se escriben de muchas maneras


def _fin_de_celular(texto: str) -> str:
    return re.sub(r"\D", "", texto)[-_DIGITOS_CELULAR:]


def contar_respaldos(carpeta: Path) -> int:
    """Respaldos de la base que todavía existen: pueden conservar la fila hasta que venzan."""
    return len(list(carpeta.glob("madypack-*.db"))) if carpeta.is_dir() else 0


def suprimir_persona(
    ruta_db: Path,
    email: str,
    ahora: datetime,
    simular: bool,
    carpeta_respaldos: Path,
    conversaciones: Sequence[str] = (),
    *,
    cotizaciones: Sequence[int] = (),
    celular: str = "",
) -> ResultadoSupresion:
    """Borra las cotizaciones de `email`, las indicadas por número y las conversaciones, en una
    transacción, y deja constancia. `celular` solo busca. Solo cuenta si `simular`."""
    buscado = _normalizar(email)
    if not (buscado or cotizaciones or celular or any(map(str.strip, conversaciones))):
        raise ValueError("falta un dato para buscar")
    ahora_utc = ahora.replace(tzinfo=UTC) if ahora.tzinfo is None else ahora.astimezone(UTC)
    with closing(_conectar(ruta_db, simular)) as con:
        ids = _cotizaciones_de(con, buscado, cotizaciones)
        a_revisar = _a_revisar(con, buscado, celular, ids)
        claves = [*(f"form-{i}" for i in ids), *filter(None, map(str.strip, conversaciones))]
        if simular:
            asistente, remotas = suprimir_conversaciones(con, claves, simular=True)
        else:
            asistente, remotas = _borrar(con, ids, claves, ahora_utc)
    return ResultadoSupresion(
        len(ids),
        contar_respaldos(carpeta_respaldos),
        simular,
        asistente,
        tuple(remotas),
        a_revisar,
        tuple(sorted(set(cotizaciones) - set(ids))),
    )


def _conectar(ruta_db: Path, simular: bool) -> sqlite3.Connection:
    if simular:
        return sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    return sqlite3.connect(ruta_db, timeout=10)


def _cotizaciones_de(con: sqlite3.Connection, email: str, numeros: Sequence[int]) -> list[int]:
    """Con `email` vacío no coincide ninguna por e-mail, aunque no tenga."""
    filas = con.execute("SELECT id, email FROM cotizaciones ORDER BY id")
    return [id_ for id_, suyo in filas if id_ in numeros or (email and _normalizar(suyo) == email)]


def _a_revisar(
    con: sqlite3.Connection, email: str, celular: str, ya: Sequence[int]
) -> tuple[int, ...]:
    """Otras que pueden ser de la persona: mismo final de celular, o el e-mail en el texto libre."""
    fin = _fin_de_celular(celular)
    en_texto = re.compile(rf"(?<![\w.+-]){re.escape(email)}(?![\w-])", re.IGNORECASE)
    filas = con.execute("SELECT id, celular, comentarios FROM cotizaciones ORDER BY id")
    return tuple(
        id_
        for id_, suyo, comentarios in filas
        if id_ not in ya
        and ((fin and _fin_de_celular(suyo) == fin) or (email and en_texto.search(comentarios)))
    )


def _borrar(
    con: sqlite3.Connection, ids: list[int], claves: list[str], ahora: datetime
) -> tuple[int, list[str]]:
    con.execute("PRAGMA secure_delete = ON")
    with con:
        asistente, remotas = suprimir_conversaciones(con, claves, simular=False)
        con.executemany("DELETE FROM cotizaciones WHERE id = ?", [(i,) for i in ids])
        if ids or asistente:
            _dejar_constancia(con, ahora, len(ids), asistente)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return asistente, remotas


def _dejar_constancia(
    con: sqlite3.Connection, ahora: datetime, cotizaciones: int, asistente: int
) -> None:
    con.execute(_TABLA_CONSTANCIA)
    columnas = {fila[1] for fila in con.execute("PRAGMA table_info(supresiones)")}
    if "asistente" not in columnas:  # tabla creada por una versión anterior del comando
        con.execute("ALTER TABLE supresiones ADD COLUMN asistente INTEGER NOT NULL DEFAULT 0")
    con.execute(
        "INSERT INTO supresiones (suprimida_en, cotizaciones, asistente) VALUES (?, ?, ?)",
        (ahora.isoformat(), cotizaciones, asistente),
    )


def _email(valor: str) -> str:
    if "@" not in valor.strip(" @"):
        raise argparse.ArgumentTypeError("no es un e-mail")
    return valor


def _celular(valor: str) -> str:
    if len(_fin_de_celular(valor)) < _DIGITOS_CELULAR:
        raise argparse.ArgumentTypeError(f"hacen falta al menos {_DIGITOS_CELULAR} dígitos")
    return valor


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Borra los datos de una persona a su pedido.")
    parser.add_argument(
        "--email", type=_email, default=None, help="e-mail de la persona que pidió la baja"
    )
    parser.add_argument(
        "--cotizacion",
        type=int,
        action="append",
        default=[],
        metavar="N",
        help="número de una cotización de la persona; se puede repetir",
    )
    parser.add_argument(
        "--celular",
        type=_celular,
        default=None,
        help="muestra las cotizaciones con ese celular; no las borra: repetir con --cotizacion",
    )
    parser.add_argument(
        "--conversacion",
        action="append",
        default=[],
        metavar="ID",
        help="conversación de la persona (id de Chatwoot o de sesión); se puede repetir",
    )
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--confirmar", action="store_true", help="borra de verdad")
    modo.add_argument("--simular", action="store_true", help="solo cuenta (es lo que hace siempre)")
    parser.add_argument(
        "--db", type=Path, default=None, help="base SQLite (default: la configurada)"
    )
    parser.add_argument("--respaldos", type=Path, default=DESTINO_POR_DEFECTO)
    parser.add_argument(
        "--ahora", type=datetime.fromisoformat, default=None, help="ISO, para pruebas"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    conversaciones = [c for c in args.conversacion if c.strip()]
    if not (args.email or args.cotizacion or args.celular or conversaciones):
        parser.error("falta un dato: --email, --cotizacion, --celular o --conversacion")
    ruta_db = args.db if args.db is not None else cargar_ajustes().ruta_base_datos
    if not ruta_db.is_file():
        print(f"no existe la base: {ruta_db}")
        return 1
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    r = suprimir_persona(
        ruta_db,
        args.email or "",
        ahora,
        not args.confirmar,
        args.respaldos,
        conversaciones,
        cotizaciones=args.cotizacion,
        celular=args.celular or "",
    )
    _informar(r, args)
    return 0


def _informar(r: ResultadoSupresion, args: argparse.Namespace) -> None:
    verbo = "se borrarían" if r.simulado else "borradas"
    print(f"cotizaciones {verbo}: {r.cotizaciones}")
    print(f"filas del asistente {verbo}: {r.asistente}")
    print(f"respaldos que pueden conservar la fila hasta vencer: {r.respaldos_con_copia}")
    print("falta a mano: en Chatwoot, buscar el e-mail y borrar el contacto y sus conversaciones")
    if r.conversaciones_chatwoot:
        print(f"conversaciones de Chatwoot vinculadas: {', '.join(r.conversaciones_chatwoot)}")
    if r.a_revisar:
        numeros = ", ".join(map(str, r.a_revisar))
        print(f"pueden ser de la misma persona, no se tocan: cotizaciones {numeros}")
        print("si lo son, repetir con --cotizacion por cada número")
    if r.inexistentes:
        print(f"no existen: cotizaciones {', '.join(map(str, r.inexistentes))}")
    if args.email and r.cotizaciones == 0:
        print("no hay cotizaciones con ese e-mail")
    if r.simulado:
        print("simulación: no se borró nada; para borrar, repetir con --confirmar")


if __name__ == "__main__":
    raise SystemExit(main())
