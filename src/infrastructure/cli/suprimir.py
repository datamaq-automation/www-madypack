# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/suprimir.py
"""Supresión de los datos de una persona a pedido (Ley 25.326, derecho de supresión).

Uso: python -m infrastructure.cli.suprimir --email DIRECCION [--simular] [--db RUTA]
     [--ahora ISO]

Qué hace:
- Borra TODAS las cotizaciones cuyo e-mail coincide (sin distinguir mayúsculas ni espacios en los
  bordes), con secure_delete y el -wal truncado: el dato no queda en el archivo.
- Deja constancia sin datos personales: una fila en `supresiones` con la fecha y la cantidad de
  cotizaciones borradas. No guarda el e-mail ni nada que identifique a la persona.
- Con --simular solo cuenta (abre la base en solo lectura) y no toca nada.

Lo que NO hace, y hay que hacer a mano (ver docs/guias/supresion-a-pedido.md):
los respaldos ya tomados conservan la fila hasta que vencen a los 12 meses, y el correo interno
de la cotización queda en las casillas de MadyPack. La salida es solo conteos: nunca imprime el
e-mail ni otros datos.
"""

from __future__ import annotations

import argparse
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.cli.respaldar_base import DESTINO_POR_DEFECTO
from src.infrastructure.settings.config import cargar_ajustes

_TABLA_CONSTANCIA = (
    "CREATE TABLE IF NOT EXISTS supresiones ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, suprimida_en TEXT NOT NULL, "
    "cotizaciones INTEGER NOT NULL)"
)


@dataclass(frozen=True, slots=True)
class ResultadoSupresion:
    cotizaciones: int
    respaldos_con_copia: int
    simulado: bool


def _normalizar(email: str) -> str:
    return email.strip().lower()


def contar_respaldos(carpeta: Path) -> int:
    """Respaldos de la base que todavía existen: pueden conservar la fila hasta que venzan."""
    return len(list(carpeta.glob("madypack-*.db"))) if carpeta.is_dir() else 0


def suprimir_persona(
    ruta_db: Path, email: str, ahora: datetime, simular: bool, carpeta_respaldos: Path
) -> ResultadoSupresion:
    """Borra las cotizaciones de `email` y deja constancia. Solo cuenta si `simular`."""
    objetivo = _normalizar(email)
    ahora_utc = ahora.replace(tzinfo=UTC) if ahora.tzinfo is None else ahora.astimezone(UTC)
    if simular:
        con = sqlite3.connect(f"{ruta_db.as_uri()}?mode=ro", uri=True, timeout=10)
    else:
        con = sqlite3.connect(ruta_db, timeout=10)
    try:
        ids = [
            fila[0]
            for fila in con.execute("SELECT id, email FROM cotizaciones")
            if _normalizar(fila[1]) == objetivo
        ]
        if ids and not simular:
            con.execute("PRAGMA secure_delete = ON")
            with con:
                con.execute(_TABLA_CONSTANCIA)
                con.executemany("DELETE FROM cotizaciones WHERE id = ?", [(i,) for i in ids])
                con.execute(
                    "INSERT INTO supresiones (suprimida_en, cotizaciones) VALUES (?, ?)",
                    (ahora_utc.isoformat(), len(ids)),
                )
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return ResultadoSupresion(len(ids), contar_respaldos(carpeta_respaldos), simular)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Borra los datos de una persona a su pedido.")
    parser.add_argument("--email", required=True, help="e-mail de la persona que pidió la baja")
    parser.add_argument("--simular", action="store_true", help="cuenta sin tocar nada")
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
    r = suprimir_persona(ruta_db, args.email, ahora, args.simular, args.respaldos)
    verbo = "se borrarían" if r.simulado else "borradas"
    print(f"cotizaciones {verbo}: {r.cotizaciones}")
    print(f"respaldos que pueden conservar la fila hasta vencer: {r.respaldos_con_copia}")
    if r.simulado:
        print("simulación: no se borró nada")
    elif r.cotizaciones == 0:
        print("no había cotizaciones con ese e-mail")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
