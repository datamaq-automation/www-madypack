# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/clustering.py
"""Agrupamiento no supervisado (k-medias y aglomerativo) en Python puro."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domain.asistente.services.ir_vectorial import (
    DocumentoVectorial,
    MotorVectorial,
    _similitud_coseno,
)


@dataclass(frozen=True, slots=True)
class ClusterTextos:
    """Clúster de textos similares con su representante y cohesión media."""

    representante: str
    cohesion: float
    textos: tuple[str, ...]


def _normalizar_l2(vec: Mapping[str, float]) -> dict[str, float]:
    norma = math.sqrt(sum(v * v for v in vec.values()))
    if norma == 0.0:
        return {}
    return {k: v / norma for k, v in vec.items()}


def _centroide(vectores: Sequence[Mapping[str, float]]) -> dict[str, float]:
    if not vectores:
        return {}
    acum: dict[str, float] = defaultdict(float)
    for vec in vectores:
        for term, peso in vec.items():
            acum[term] += peso
    n = float(len(vectores))
    return _normalizar_l2({term: suma / n for term, suma in acum.items()})


def _vectorizar_textos(
    textos: Sequence[str],
) -> tuple[list[str], list[Mapping[str, float]]]:
    limpios = [t.strip() for t in textos if t.strip()]
    if not limpios:
        return [], []
    docs = [DocumentoVectorial(str(i), texto) for i, texto in enumerate(limpios)]
    motor = MotorVectorial.construir(docs, usar_idf=True)
    vectores = [motor.vectores[str(i)] for i in range(len(limpios))]
    return limpios, vectores


def _resumir_cluster(
    indices: Sequence[int],
    textos: Sequence[str],
    vectores: Sequence[Mapping[str, float]],
) -> ClusterTextos:
    vecs = [vectores[i] for i in indices]
    centro = _centroide(vecs)
    sims = [(i, _similitud_coseno(vectores[i], centro)) for i in indices]
    rep_idx = max(sims, key=lambda par: (par[1], -par[0]))[0]
    cohesion = sum(s for _, s in sims) / len(sims)
    miembros = tuple(textos[i] for i in indices)
    return ClusterTextos(
        representante=textos[rep_idx],
        cohesion=round(cohesion, 4),
        textos=miembros,
    )


def _ordenar_clusters(clusters: Sequence[ClusterTextos]) -> list[ClusterTextos]:
    return sorted(clusters, key=lambda c: (-len(c.textos), -c.cohesion, c.representante))


def _semillas_farthest_first(
    vectores: Sequence[Mapping[str, float]], k: int
) -> list[dict[str, float]]:
    elegidos = [0]
    while len(elegidos) < k:
        siguiente = min(
            (i for i in range(len(vectores)) if i not in elegidos),
            key=lambda i: max(_similitud_coseno(vectores[i], vectores[e]) for e in elegidos),
        )
        elegidos.append(siguiente)
    return [dict(vectores[i]) for i in elegidos]


def _asignar_kmeans(
    vectores: Sequence[Mapping[str, float]],
    centroides: Sequence[Mapping[str, float]],
) -> list[list[int]]:
    k_eff = len(centroides)
    nuevos: list[list[int]] = [[] for _ in range(k_eff)]
    for idx, vec in enumerate(vectores):
        mejor = max(range(k_eff), key=lambda c: _similitud_coseno(vec, centroides[c]))
        nuevos[mejor].append(idx)
    return nuevos


def kmeans(
    textos: Sequence[str],
    *,
    k: int = 3,
    max_iter: int = 20,
) -> list[ClusterTextos]:
    """Agrupa textos en `k` clústeres mediante k-medias esférico (similitud coseno)."""
    if k < 1:
        raise ValueError("k debe ser >= 1")
    limpios, vectores = _vectorizar_textos(textos)
    if not limpios:
        return []
    k_eff = min(k, len(limpios))
    centroides = _semillas_farthest_first(vectores, k_eff)
    grupos: list[list[int]] = [[] for _ in range(k_eff)]
    for _ in range(max_iter):
        nuevos = _asignar_kmeans(vectores, centroides)
        if nuevos == grupos:
            break
        grupos = nuevos
        centroides = [
            _centroide([vectores[i] for i in g]) if g else centroides[c]
            for c, g in enumerate(grupos)
        ]
    resumenes = [_resumir_cluster(g, limpios, vectores) for g in grupos if g]
    return _ordenar_clusters(resumenes)


def _par_mas_cercano(
    grupos: Sequence[list[int]],
    vectores: Sequence[Mapping[str, float]],
) -> tuple[int, int]:
    centroides = [_centroide([vectores[i] for i in g]) for g in grupos]
    mejor_par = (0, 1)
    mejor_sim = -1.0
    for i in range(len(grupos)):
        for j in range(i + 1, len(grupos)):
            sim = _similitud_coseno(centroides[i], centroides[j])
            if sim > mejor_sim:
                mejor_sim = sim
                mejor_par = (i, j)
    return mejor_par


def clustering_aglomerativo(
    textos: Sequence[str],
    *,
    k: int = 3,
) -> list[ClusterTextos]:
    """Agrupamiento jerárquico aglomerativo por similitud coseno entre centroides."""
    if k < 1:
        raise ValueError("k debe ser >= 1")
    limpios, vectores = _vectorizar_textos(textos)
    if not limpios:
        return []
    grupos: list[list[int]] = [[i] for i in range(len(limpios))]
    while len(grupos) > k:
        i, j = _par_mas_cercano(grupos, vectores)
        grupos[i].extend(grupos[j])
        grupos.pop(j)
    resumenes = [_resumir_cluster(g, limpios, vectores) for g in grupos]
    return _ordenar_clusters(resumenes)
