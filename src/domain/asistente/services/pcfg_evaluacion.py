# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/pcfg_evaluacion.py
"""Gramáticas probabilísticas (PCFG) y evaluación cuantitativa de modelos (#272)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from src.domain.asistente.services.cfg import (
    GramaticaCFG,
    NodoSintactico,
    ProduccionCFG,
    parsear_cfg,
)
from src.domain.asistente.services.ir_vectorial import ClasificadorKNN
from src.domain.asistente.services.ngrams import ClasificadorNGrams


@dataclass(frozen=True, slots=True)
class ProduccionPCFG:
    """Producción CFG asociada a una probabilidad en (0, 1]."""

    regla: ProduccionCFG
    probabilidad: float


@dataclass(frozen=True, slots=True)
class GramaticaPCFG:
    """Gramática probabilística construida sobre una CFG y pesos de producciones."""

    cfg: GramaticaCFG
    probabilidades: Mapping[ProduccionCFG, float]

    @classmethod
    def desde_producciones(
        cls,
        inicio: str,
        producciones: Sequence[ProduccionPCFG],
        lexico: Mapping[str, frozenset[str]],
    ) -> GramaticaPCFG:
        """Crea una PCFG validando que todas las probabilidades sean > 0."""
        for p in producciones:
            if not (0.0 < p.probabilidad <= 1.0):
                raise ValueError(f"probabilidad inválida en {p.regla}: {p.probabilidad}")
        cfg = GramaticaCFG(
            inicio=inicio,
            producciones=tuple(p.regla for p in producciones),
            lexico=lexico,
        )
        probs = {p.regla: p.probabilidad for p in producciones}
        return cls(cfg=cfg, probabilidades=probs)


def log_probabilidad_arbol(nodo: NodoSintactico, pcfg: GramaticaPCFG) -> float:
    """Calcula la log-probabilidad de un árbol sintáctico sumando sus producciones."""
    if not nodo.hijos:
        return 0.0
    regla = ProduccionCFG(nodo.simbolo, tuple(h.simbolo for h in nodo.hijos))
    prob = pcfg.probabilidades.get(regla, 1e-6)
    total = math.log(prob)
    for hijo in nodo.hijos:
        total += log_probabilidad_arbol(hijo, pcfg)
    return total


def mejor_arbol_pcfg(
    tokens: Sequence[str],
    pcfg: GramaticaPCFG,
) -> tuple[NodoSintactico, float] | None:
    """Devuelve `(arbol, probabilidad)` de mayor probabilidad o `None` si no parsea."""
    arboles = parsear_cfg(tokens, pcfg.cfg)
    if not arboles:
        return None
    puntuados = [(arbol, log_probabilidad_arbol(arbol, pcfg)) for arbol in arboles]
    mejor, mejor_log = max(puntuados, key=lambda item: item[1])
    return mejor, math.exp(mejor_log)


@dataclass(frozen=True, slots=True)
class MetricasClase:
    """Métricas de clasificación para una clase individual."""

    precision: float
    recall: float
    f1: float
    soporte: int


@dataclass(frozen=True, slots=True)
class ResultadoEvaluacion:
    """Resumen cuantitativo de evaluación sobre un conjunto etiquetado."""

    exactitud: float
    macro_f1: float
    por_clase: Mapping[str, MetricasClase]
    matriz_confusion: Mapping[tuple[str, str], int]


def _div(num: float, den: float) -> float:
    return num / den if den else 0.0


def _metrica_clase(
    clase: str,
    matriz: Mapping[tuple[str, str], int],
    clases: Sequence[str],
) -> MetricasClase:
    vp = matriz.get((clase, clase), 0)
    fp = sum(matriz.get((otra, clase), 0) for otra in clases if otra != clase)
    fn = sum(matriz.get((clase, otra), 0) for otra in clases if otra != clase)
    soporte = vp + fn
    precision = _div(vp, vp + fp)
    recall = _div(vp, soporte)
    f1 = _div(2 * precision * recall, precision + recall)
    return MetricasClase(precision=precision, recall=recall, f1=f1, soporte=soporte)


def evaluar_clasificacion(
    reales: Sequence[str],
    predichas: Sequence[str],
) -> ResultadoEvaluacion:
    """Calcula exactitud, precisión, recall, F1 por clase, macro-F1 y matriz de confusión."""
    if len(reales) != len(predichas):
        raise ValueError("reales y predichas deben tener igual longitud")
    if not reales:
        raise ValueError("el conjunto de evaluación no puede estar vacío")
    matriz = dict(Counter(zip(reales, predichas, strict=True)))
    clases = sorted(set(reales) | set(predichas))
    por_clase = {c: _metrica_clase(c, matriz, clases) for c in clases}
    aciertos = sum(matriz.get((c, c), 0) for c in clases)
    exactitud = aciertos / len(reales)
    macro_f1 = sum(m.f1 for m in por_clase.values()) / len(por_clase)
    return ResultadoEvaluacion(
        exactitud=exactitud,
        macro_f1=macro_f1,
        por_clase=por_clase,
        matriz_confusion=matriz,
    )


class _PredictorUmbral(Protocol):
    def predecir_con_umbral(self, texto: str, *, umbral: float = 0.60) -> str: ...


def evaluar_kfold(
    ejemplos: Sequence[tuple[str, str]],
    *,
    k: int = 5,
    n: int = 2,
    k_suavizado: float = 1.0,
    umbral: float = 0.0,
    modelo_fn: Callable[[Sequence[tuple[str, str]]], _PredictorUmbral] | None = None,
) -> ResultadoEvaluacion:
    """Validación cruzada determinista en `k` pliegues estratificados por clase."""
    if k < 2:
        raise ValueError("k debe ser >= 2")
    if len(ejemplos) < k:
        raise ValueError("la cantidad de ejemplos debe ser >= k")
    ordenados = sorted(ejemplos, key=lambda par: par[1])
    pliegues: list[list[tuple[str, str]]] = [[] for _ in range(k)]
    for idx, par in enumerate(ordenados):
        pliegues[idx % k].append(par)

    constructor = modelo_fn or (
        lambda tr: ClasificadorNGrams.entrenar(tr, n=n, k_suavizado=k_suavizado)
    )
    reales: list[str] = []
    predichas: list[str] = []
    for indice_val in range(k):
        entrenamiento = [
            par for idx, pliegue in enumerate(pliegues) if idx != indice_val for par in pliegue
        ]
        modelo = constructor(entrenamiento)
        for texto, etiqueta in pliegues[indice_val]:
            reales.append(etiqueta)
            predichas.append(modelo.predecir_con_umbral(texto, umbral=umbral))
    return evaluar_clasificacion(reales, predichas)


def evaluar_kfold_knn(
    ejemplos: Sequence[tuple[str, str]],
    *,
    k_pliegues: int = 5,
    k_vecinos: int = 5,
    umbral: float = 0.0,
) -> ResultadoEvaluacion:
    """Validación cruzada k-fold usando `ClasificadorKNN` sobre similitud coseno TF-IDF."""
    return evaluar_kfold(
        ejemplos,
        k=k_pliegues,
        umbral=umbral,
        modelo_fn=lambda tr: ClasificadorKNN.entrenar(tr, k=k_vecinos),
    )
