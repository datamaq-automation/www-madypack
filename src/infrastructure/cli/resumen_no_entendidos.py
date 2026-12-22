# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/resumen_no_entendidos.py
"""Agrupa mensajes enmascarados de `asistente_no_entendidos` para mejorar el bot."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from src.application.asistente.dtos.no_entendidos import (
    GrupoNoEntendidosResponse,
    ResumirNoEntendidosRequest,
)
from src.application.asistente.use_cases.resumen_no_entendidos import (
    ResumirNoEntendidosUseCase,
)
from src.infrastructure.settings.config import cargar_ajustes
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite


def _formatear_texto(grupos: Sequence[GrupoNoEntendidosResponse]) -> str:
    if not grupos:
        return "Sin mensajes en asistente_no_entendidos."
    lineas = [f"Grupos de no entendidos: {len(grupos)}"]
    for idx, grupo in enumerate(grupos, start=1):
        lineas.append(f"{idx}. [{grupo.total}] {grupo.representante}")
        for var, cant in grupo.variantes[1:]:
            lineas.append(f"   - ({cant}) {var}")
    return "\n".join(lineas)


def _agrupar_por_metodo(
    textos: Sequence[str], *, metodo: str, umbral: float, k: int
) -> list[GrupoNoEntendidosResponse]:
    res = ResumirNoEntendidosUseCase().execute(
        ResumirNoEntendidosRequest(textos=tuple(textos), metodo=metodo, umbral=umbral, k=k)
    )
    return list(res.grupos)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.infrastructure.cli.resumen_no_entendidos")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--umbral", type=float, default=0.45)
    parser.add_argument("--limite", type=int, default=500)
    parser.add_argument("--metodo", choices=("greedy", "kmeans", "aglomerativo"), default="greedy")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        ruta_db = args.db if args.db is not None else cargar_ajustes().ruta_base_datos
        repo = RepositorioConversacionesSQLite(ruta_db, lambda m: m)
        textos = repo.listar_no_entendidos(limite=args.limite)
        grupos = _agrupar_por_metodo(textos, metodo=args.metodo, umbral=args.umbral, k=args.k)
    except (OSError, ValueError) as error:
        print(f"resumen_no_entendidos: {error}", file=sys.stderr)
        return 1
    if args.json:
        payload = [
            {
                "representante": g.representante,
                "total": g.total,
                "variantes": [{"texto": t, "cantidad": c} for t, c in g.variantes],
            }
            for g in grupos
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_formatear_texto(grupos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
