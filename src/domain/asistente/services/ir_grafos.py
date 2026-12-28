# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/ir_grafos.py
"""Ranking por grafos (PageRank y HITS) sobre base de conocimiento (#275)."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GrafoConocimiento:
    """Grafo dirigido de documentos, preguntas y productos del dominio."""

    nodos: tuple[str, ...]
    salientes: Mapping[str, frozenset[str]]
    entrantes: Mapping[str, frozenset[str]]

    @classmethod
    def construir(
        cls,
        nodos: Sequence[str],
        aristas: Sequence[tuple[str, str]],
    ) -> GrafoConocimiento:
        """Construye un grafo dirigido sin auto-bucles duplicados."""
        ordenados = tuple(dict.fromkeys(nodos))
        conjunto = set(ordenados)
        sal: dict[str, set[str]] = {n: set() for n in ordenados}
        ent: dict[str, set[str]] = {n: set() for n in ordenados}
        for origen, destino in aristas:
            if origen in conjunto and destino in conjunto and origen != destino:
                sal[origen].add(destino)
                ent[destino].add(origen)
        return cls(
            nodos=ordenados,
            salientes={n: frozenset(v) for n, v in sal.items()},
            entrantes={n: frozenset(v) for n, v in ent.items()},
        )


@dataclass(frozen=True, slots=True)
class ResultadoHITS:
    """Puntajes L2-normalizados de autoridades y hubs."""

    autoridades: Mapping[str, float]
    hubs: Mapping[str, float]


def _paso_pagerank(
    grafo: GrafoConocimiento,
    actual: Mapping[str, float],
    d: float,
) -> dict[str, float]:
    n = len(grafo.nodos)
    base = (1.0 - d) / n
    colgante = sum(actual[nodo] for nodo in grafo.nodos if not grafo.salientes[nodo])
    aporte_colgante = d * colgante / n
    nuevo: dict[str, float] = {}
    for nodo in grafo.nodos:
        suma_ent = sum(actual[ori] / len(grafo.salientes[ori]) for ori in grafo.entrantes[nodo])
        nuevo[nodo] = base + aporte_colgante + d * suma_ent
    return nuevo


def pagerank(
    grafo: GrafoConocimiento,
    *,
    amortiguamiento: float = 0.85,
    iteraciones: int = 50,
    tolerancia: float = 1e-8,
) -> dict[str, float]:
    """Calcula PageRank iterativo con manejo de nodos colgantes (suma 1.0)."""
    if not grafo.nodos:
        return {}
    if not (0.0 < amortiguamiento < 1.0):
        raise ValueError("amortiguamiento debe estar en (0, 1)")
    n = len(grafo.nodos)
    puntajes = {nodo: 1.0 / n for nodo in grafo.nodos}
    for _ in range(iteraciones):
        siguiente = _paso_pagerank(grafo, puntajes, amortiguamiento)
        delta = sum(abs(siguiente[k] - puntajes[k]) for k in grafo.nodos)
        puntajes = siguiente
        if delta < tolerancia:
            break
    return puntajes


def _normalizar_l2(valores: Mapping[str, float]) -> dict[str, float]:
    norma = math.sqrt(sum(v * v for v in valores.values()))
    if norma == 0.0:
        return dict.fromkeys(valores, 0.0)
    return {k: v / norma for k, v in valores.items()}


def hits(
    grafo: GrafoConocimiento,
    *,
    iteraciones: int = 50,
    tolerancia: float = 1e-8,
) -> ResultadoHITS:
    """Calcula autoridades y hubs (algoritmo HITS) normalizados L2."""
    if not grafo.nodos:
        return ResultadoHITS(autoridades={}, hubs={})
    hubs = dict.fromkeys(grafo.nodos, 1.0)
    aut = dict.fromkeys(grafo.nodos, 1.0)
    for _ in range(iteraciones):
        nuevas_aut = _normalizar_l2(
            {n: sum(hubs[ori] for ori in grafo.entrantes[n]) for n in grafo.nodos}
        )
        nuevos_hubs = _normalizar_l2(
            {n: sum(nuevas_aut[dst] for dst in grafo.salientes[n]) for n in grafo.nodos}
        )
        delta = sum(abs(nuevas_aut[n] - aut[n]) for n in grafo.nodos)
        aut, hubs = nuevas_aut, nuevos_hubs
        if delta < tolerancia:
            break
    return ResultadoHITS(autoridades=aut, hubs=hubs)


def combinar_ranking(
    puntajes_texto: Mapping[str, float],
    autoridad: Mapping[str, float],
    *,
    peso_texto: float = 0.7,
) -> tuple[tuple[str, float], ...]:
    """Combina relevancia textual con autoridad del grafo en orden descendente."""
    claves = set(puntajes_texto) | set(autoridad)
    combinados = defaultdict(float)
    for k in claves:
        combinados[k] = peso_texto * puntajes_texto.get(k, 0.0) + (
            1.0 - peso_texto
        ) * autoridad.get(k, 0.0)
    ordenados = sorted(combinados.items(), key=lambda par: (-par[1], par[0]))
    return tuple(ordenados)
