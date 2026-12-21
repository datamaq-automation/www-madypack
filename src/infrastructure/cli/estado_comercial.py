# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/estado_comercial.py
"""Seguimiento comercial de las cotizaciones (ISO 9001 8.2 y 9.1.2).

Uso:
  python -m infrastructure.cli.estado_comercial listar [--email DIRECCION] [--db RUTA]
  python -m infrastructure.cli.estado_comercial marcar --id N --estado ESTADO [--simular]
                                                        [--db RUTA] [--ahora ISO]

Estados: nueva, contactada, cotizada, ganada, perdida. Toda cotización nace «nueva».
- `listar` sin opciones cuenta cotizaciones por estado. Con `--email` muestra el id, la fecha y el
  estado de las de esa persona (para hallar el id de `marcar`), sin nombre ni otros datos.
- `marcar` cambia el estado. La PRIMERA vez que una cotización sale de «nueva» se guarda
  `primera_respuesta_en` (el instante del cambio); después no se vuelve a tocar. Volver a «nueva»
  no borra esa fecha: la primera respuesta ya ocurrió. Con `--simular` no escribe nada.

Es un comando explícito: no corre solo. Reglas de negocio en `aplicar_estado` (función pura).
"""

from __future__ import annotations

import argparse
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from src.application.cotizaciones.dtos.cotizacion import ESTADOS_COMERCIALES
from src.domain.cotizaciones.entities import EstadoComercial
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.settings.config import cargar_ajustes


class ErrorDeEstado(Exception):
    """El cambio pedido no se puede hacer. El mensaje no incluye datos personales."""


def aplicar_estado(
    actual: EstadoComercial,
    primera_respuesta: str | None,
    nuevo: EstadoComercial,
    ahora: datetime,
) -> tuple[EstadoComercial, str | None]:
    """Devuelve (estado, primera_respuesta_en) tras el cambio. La primera respuesta se fija una
    sola vez, al salir de «nueva» por primera vez."""
    if nuevo == actual:
        raise ErrorDeEstado(f"la cotización ya está «{actual}»")
    if primera_respuesta is None and actual == "nueva" and nuevo != "nueva":
        primera_respuesta = ahora.isoformat()
    return nuevo, primera_respuesta


def contar_por_estado(ruta_db: Path) -> dict[str, int]:
    with closing(sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
        filas = dict(
            con.execute("SELECT estado_comercial, COUNT(*) FROM cotizaciones GROUP BY 1").fetchall()
        )
    return {estado: int(filas.get(estado, 0)) for estado in ESTADOS_COMERCIALES}


def buscar_por_email(ruta_db: Path, email: str) -> list[tuple[int, str, str]]:
    objetivo = email.strip().lower()
    with closing(sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
        return [
            (int(i), creada, estado)
            for i, creada, estado, correo in con.execute(
                "SELECT id, creada_en, estado_comercial, email FROM cotizaciones ORDER BY id"
            )
            if correo.strip().lower() == objetivo
        ]


def marcar(
    ruta_db: Path, id_: int, nuevo: EstadoComercial, ahora: datetime, simular: bool
) -> tuple[EstadoComercial, EstadoComercial]:
    """Cambia el estado de la cotización `id_`. Devuelve (antes, después)."""
    con = sqlite3.connect(ruta_db, timeout=10)
    try:
        con.execute("BEGIN IMMEDIATE")
        fila = con.execute(
            "SELECT estado_comercial, primera_respuesta_en FROM cotizaciones WHERE id = ?", (id_,)
        ).fetchone()
        if fila is None:
            raise ErrorDeEstado("no existe una cotización con ese id")
        antes: EstadoComercial = fila[0]
        despues, primera = aplicar_estado(antes, fila[1], nuevo, ahora)
        if simular:
            con.execute("ROLLBACK")
        else:
            con.execute(
                "UPDATE cotizaciones SET estado_comercial = ?, primera_respuesta_en = ? "
                "WHERE id = ?",
                (despues, primera, id_),
            )
            con.execute("COMMIT")
        return antes, despues
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Seguimiento comercial de las cotizaciones.")
    parser.add_argument(
        "--db", type=Path, default=None, help="base SQLite (default: la configurada)"
    )
    sub = parser.add_subparsers(dest="orden", required=True)
    listar = sub.add_parser("listar", help="cuenta por estado, o busca por e-mail")
    listar.add_argument("--email", default=None)
    cambiar = sub.add_parser("marcar", help="cambia el estado de una cotización")
    cambiar.add_argument("--id", type=int, required=True)
    cambiar.add_argument("--estado", choices=get_args(EstadoComercial), required=True)
    cambiar.add_argument("--simular", action="store_true")
    cambiar.add_argument("--ahora", type=datetime.fromisoformat, default=None, help="solo pruebas")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ruta_db = args.db if args.db is not None else cargar_ajustes().ruta_base_datos
    if not ruta_db.is_file():
        print(f"no existe la base: {ruta_db}")
        return 1
    if args.orden == "listar":
        return _listar(ruta_db, args.email)
    return _marcar(ruta_db, args)


def _listar(ruta_db: Path, email: str | None) -> int:
    if email is not None:
        for id_, creada, estado in buscar_por_email(ruta_db, email):
            print(f"id {id_} · {creada[:10]} · {estado}")
        return 0
    for estado, cantidad in contar_por_estado(ruta_db).items():
        print(f"{estado}: {cantidad}")
    return 0


def _marcar(ruta_db: Path, args: argparse.Namespace) -> int:
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    try:
        antes, despues = marcar(ruta_db, args.id, args.estado, ahora, args.simular)
    except ErrorDeEstado as error:
        print(f"no se cambió: {error}")
        return 1
    verbo = "cambiaría" if args.simular else "cambió"
    print(f"cotización {args.id}: {verbo} de «{antes}» a «{despues}»")
    if args.simular:
        print("simulación: no se escribió nada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
