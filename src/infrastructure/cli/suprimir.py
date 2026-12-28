# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/suprimir.py
"""Supresión de los datos de una persona a pedido (Ley 25.326, derecho de supresión).

Uso: python -m src.infrastructure.cli.suprimir --email DIRECCION [--conversacion ID ...]
     [--confirmar] [--db RUTA] [--respaldos CARPETA] [--ahora ISO]

Por defecto SIMULA: cuenta (abre la base en solo lectura) y no toca nada. Borra solo con
--confirmar.

Qué borra, con secure_delete y el -wal truncado (el dato no queda en el archivo):
- TODAS las cotizaciones cuyo e-mail coincide (sin distinguir mayúsculas ni espacios en los bordes).
- Lo que la base guarda de la copia de esas cotizaciones en Chatwoot (sesión `form-<id>`).
- Lo que guarda de cada conversación indicada con --conversacion (id de Chatwoot o de sesión). Hace
  falta indicarla porque la base no vincula una conversación del asistente con un e-mail.
- Deja constancia sin datos personales: una fila en `supresiones` con la fecha y las cantidades.

Lo que NO hace, y hay que hacer a mano (ver docs/guias/supresion-a-pedido.md): borrar el contacto en
Chatwoot (el comando lo avisa), los correos de las casillas de MadyPack y los respaldos ya tomados,
que conservan la fila hasta que vencen. Los mensajes no entendidos del asistente se guardan
enmascarados y sin id: no se pueden atribuir a nadie y vencen a los 12 meses.
La salida son conteos y números de conversación: nunca imprime el e-mail ni otros datos.
"""

from __future__ import annotations

import argparse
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


def _normalizar(email: str) -> str:
    return email.strip().lower()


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
) -> ResultadoSupresion:
    """Borra las cotizaciones de `email` y las conversaciones indicadas, en una transacción, y deja
    constancia. Solo cuenta si `simular`."""
    ahora_utc = ahora.replace(tzinfo=UTC) if ahora.tzinfo is None else ahora.astimezone(UTC)
    with closing(_conectar(ruta_db, simular)) as con:
        ids = _cotizaciones_de(con, _normalizar(email))
        claves = [*(f"form-{i}" for i in ids), *filter(None, map(str.strip, conversaciones))]
        if simular:
            asistente, remotas = suprimir_conversaciones(con, claves, simular=True)
        else:
            asistente, remotas = _borrar(con, ids, claves, ahora_utc)
    return ResultadoSupresion(
        len(ids), contar_respaldos(carpeta_respaldos), simular, asistente, tuple(remotas)
    )


def _conectar(ruta_db: Path, simular: bool) -> sqlite3.Connection:
    if simular:
        return sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    return sqlite3.connect(ruta_db, timeout=10)


def _cotizaciones_de(con: sqlite3.Connection, objetivo: str) -> list[int]:
    filas = con.execute("SELECT id, email FROM cotizaciones")
    return [id_ for id_, email in filas if _normalizar(email) == objetivo]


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Borra los datos de una persona a su pedido.")
    parser.add_argument("--email", required=True, help="e-mail de la persona que pidió la baja")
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
    args = _parser().parse_args(argv)
    ruta_db = args.db if args.db is not None else cargar_ajustes().ruta_base_datos
    if not ruta_db.is_file():
        print(f"no existe la base: {ruta_db}")
        return 1
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    r = suprimir_persona(
        ruta_db, args.email, ahora, not args.confirmar, args.respaldos, args.conversacion
    )
    verbo = "se borrarían" if r.simulado else "borradas"
    print(f"cotizaciones {verbo}: {r.cotizaciones}")
    print(f"filas del asistente {verbo}: {r.asistente}")
    print(f"respaldos que pueden conservar la fila hasta vencer: {r.respaldos_con_copia}")
    print("falta a mano: en Chatwoot, buscar el e-mail y borrar el contacto y sus conversaciones")
    if r.conversaciones_chatwoot:
        print(f"conversaciones de Chatwoot vinculadas: {', '.join(r.conversaciones_chatwoot)}")
    if r.cotizaciones == 0:
        print("no hay cotizaciones con ese e-mail")
    if r.simulado:
        print("simulación: no se borró nada; para borrar, repetir con --confirmar")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
