# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/use_cases/resumen_no_entendidos.py
"""Caso de uso para agrupar mensajes enmascarados de `asistente_no_entendidos`."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from src.application.asistente.dtos.no_entendidos import (
    GrupoNoEntendidosResponse,
    ResumirNoEntendidosRequest,
    ResumirNoEntendidosResponse,
)
from src.domain.asistente.services.clustering import clustering_aglomerativo, kmeans
from src.domain.asistente.services.ir_vectorial import DocumentoVectorial, MotorVectorial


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


def _agrupar_greedy(
    textos: Sequence[str],
    *,
    umbral: float = 0.45,
) -> list[GrupoNoEntendidosResponse]:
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
        GrupoNoEntendidosResponse(
            representante=g[0],
            total=sum(conteos[t] for t in g),
            variantes=tuple((t, conteos[t]) for t in g),
        )
        for g in grupos
    ]
    return sorted(salida, key=lambda g: (-g.total, g.representante))


class ResumirNoEntendidosUseCase:
    """Agrupa consultas no entendidas con el método elegido (greedy, kmeans o aglomerativo)."""

    def execute(self, request: ResumirNoEntendidosRequest) -> ResumirNoEntendidosResponse:
        if request.metodo == "greedy":
            grupos = _agrupar_greedy(request.textos, umbral=request.umbral)
            return ResumirNoEntendidosResponse(grupos=tuple(grupos))
        clusters = (
            kmeans(request.textos, k=request.k)
            if request.metodo == "kmeans"
            else clustering_aglomerativo(request.textos, k=request.k)
        )
        grupos = [
            GrupoNoEntendidosResponse(
                representante=c.representante,
                total=len(c.textos),
                variantes=tuple(Counter(c.textos).most_common()),
            )
            for c in clusters
        ]
        return ResumirNoEntendidosResponse(grupos=tuple(grupos))
