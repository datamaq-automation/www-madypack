# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/resumen_no_entendidos.py
"""Agrupa mensajes enmascarados de `asistente_no_entendidos` para mejorar el bot."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from src.domain.asistente.services.clustering import clustering_aglomerativo, kmeans
from src.domain.asistente.services.ir_vectorial import DocumentoVectorial, MotorVectorial
from src.infrastructure.settings.config import cargar_ajustes
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite


@dataclass(frozen=True, slots=True)
class GrupoNoEntendidos:
    """Clúster de consultas enmascaradas similares con su frecuencia total."""

    representante: str
    total: int
    variantes: tuple[tuple[str, int], ...]


def _asignar_a_grupo(grupos: list[list[str]], texto: str, umbral: float) -> None:
    if not grupos:
        grupos.append([texto])
        return
    docs = [DocumentoVectorial(str(i), g[0]) for i, g in enumerate(grupos)]
    motor = MotorVectorial.construir(docs, usar_idf=True)
    mejores = motor.buscar(texto, k=1, umbral=umbral)
    if mejores:
        grupos[int(mejores[0].id)].append(texto)
    else:
        grupos.append([texto])


def agrupar_no_entendidos(
    textos: Sequence[str],
    *,
    umbral: float = 0.45,
) -> list[GrupoNoEntendidos]:
    """Agrupa textos repetidos o similares usando similitud coseno TF-IDF."""
    if not 0.0 <= umbral <= 1.0:
        raise ValueError("umbral debe estar en [0.0, 1.0]")
    conteos = Counter(t.strip() for t in textos if t.strip())
    if not conteos:
        return []
    grupos: list[list[str]] = []
    for texto, _ in conteos.most_common():
        _asignar_a_grupo(grupos, texto, umbral)
    salida = [
        GrupoNoEntendidos(
            representante=g[0],
            total=sum(conteos[t] for t in g),
            variantes=tuple((t, conteos[t]) for t in g),
        )
        for g in grupos
    ]
    return sorted(salida, key=lambda g: (-g.total, g.representante))


def _formatear_texto(grupos: Sequence[GrupoNoEntendidos]) -> str:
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
) -> list[GrupoNoEntendidos]:
    if metodo == "greedy":
        return agrupar_no_entendidos(textos, umbral=umbral)
    clusters = kmeans(textos, k=k) if metodo == "kmeans" else clustering_aglomerativo(textos, k=k)
    return [
        GrupoNoEntendidos(
            representante=c.representante,
            total=len(c.textos),
            variantes=tuple(Counter(c.textos).most_common()),
        )
        for c in clusters
    ]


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
