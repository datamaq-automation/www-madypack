# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/hmm.py
"""Modelo oculto de Markov (HMM) y decodificación Viterbi en log-espacio (#301)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_LOG_CERO = -1e18
_VAR_MIN = 1e-6
_VAR_ENTRENAMIENTO = 0.05
_PROB_MIN = 1e-12


def _log_seguro(prob: float) -> float:
    return math.log(prob) if prob > _PROB_MIN else _LOG_CERO


@dataclass(frozen=True, slots=True)
class EstadoGaussiano:
    """Emisión gaussiana diagonal por estado oculto."""

    nombre: str
    medias: tuple[float, ...]
    varianzas: tuple[float, ...]

    def log_verosimilitud(self, observacion: Sequence[float]) -> float:
        if len(observacion) != len(self.medias):
            raise ValueError("dimensión de observación incompatible con el estado")
        total = 0.0
        for x, mu, var in zip(observacion, self.medias, self.varianzas, strict=True):
            v = max(_VAR_MIN, var)
            diff = x - mu
            total += -0.5 * (math.log(2.0 * math.pi * v) + (diff * diff) / v)
        return total


@dataclass(frozen=True, slots=True)
class ModeloHMM:
    """HMM continuo con emisiones gaussianas diagonales."""

    estados: tuple[EstadoGaussiano, ...]
    inicial: Mapping[str, float]
    transicion: Mapping[str, Mapping[str, float]]

    def log_inicial(self, estado: str) -> float:
        return _log_seguro(self.inicial.get(estado, 0.0))

    def log_transicion(self, origen: str, destino: str) -> float:
        return _log_seguro(self.transicion.get(origen, {}).get(destino, 0.0))


@dataclass(frozen=True, slots=True)
class ResultadoViterbi:
    """Camino de estados más probable y su log-probabilidad conjunta."""

    camino: tuple[str, ...]
    log_probabilidad: float


def _paso_viterbi(
    modelo: ModeloHMM,
    previos: Sequence[float],
    obs: Sequence[float],
) -> tuple[list[float], list[int]]:
    nombres = [e.nombre for e in modelo.estados]
    actuales: list[float] = []
    punteros: list[int] = []
    for estado in modelo.estados:
        emision = estado.log_verosimilitud(obs)
        mejor_idx = max(
            range(len(nombres)),
            key=lambda i: previos[i] + modelo.log_transicion(nombres[i], estado.nombre),
        )
        mejor_score = (
            previos[mejor_idx] + modelo.log_transicion(nombres[mejor_idx], estado.nombre) + emision
        )
        actuales.append(mejor_score)
        punteros.append(mejor_idx)
    return actuales, punteros


def viterbi(modelo: ModeloHMM, observaciones: Sequence[Sequence[float]]) -> ResultadoViterbi:
    """Decodifica la secuencia de estados más probable en log-espacio."""
    if not modelo.estados or not observaciones:
        raise ValueError("el modelo y las observaciones no pueden estar vacíos")
    nombres = [e.nombre for e in modelo.estados]
    scores = [
        modelo.log_inicial(e.nombre) + e.log_verosimilitud(observaciones[0]) for e in modelo.estados
    ]
    tabla_punteros: list[list[int]] = []
    for obs in observaciones[1:]:
        scores, punteros = _paso_viterbi(modelo, scores, obs)
        tabla_punteros.append(punteros)

    ultimo = max(range(len(scores)), key=lambda i: scores[i])
    indices = [ultimo]
    for punteros in reversed(tabla_punteros):
        indices.append(punteros[indices[-1]])
    indices.reverse()
    return ResultadoViterbi(
        camino=tuple(nombres[i] for i in indices),
        log_probabilidad=scores[ultimo],
    )


def _estadisticas_segmento(
    vectores: Sequence[Sequence[float]],
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    dim = len(vectores[0])
    n = len(vectores)
    medias = tuple(sum(v[d] for v in vectores) / n for d in range(dim))
    varianzas = tuple(
        max(_VAR_ENTRENAMIENTO, sum((v[d] - medias[d]) ** 2 for v in vectores) / n)
        for d in range(dim)
    )
    return medias, varianzas


def _agrupar_por_estado(
    secuencias: Sequence[Sequence[Sequence[float]]],
    n_estados: int,
) -> list[list[Sequence[float]]]:
    grupos: list[list[Sequence[float]]] = [[] for _ in range(n_estados)]
    for seq in secuencias:
        for idx, vec in enumerate(seq):
            cubeta = min(n_estados - 1, (idx * n_estados) // max(1, len(seq)))
            grupos[cubeta].append(vec)
    return grupos


def _transiciones_izquierda_derecha(
    estados: Sequence[EstadoGaussiano],
) -> dict[str, dict[str, float]]:
    transicion: dict[str, dict[str, float]] = {}
    ultimo = len(estados) - 1
    for i, estado in enumerate(estados):
        if i == ultimo:
            transicion[estado.nombre] = {estado.nombre: 1.0}
        else:
            transicion[estado.nombre] = {estado.nombre: 0.7, estados[i + 1].nombre: 0.3}
    return transicion


def entrenar_hmm_izquierda_derecha(
    etiqueta: str,
    secuencias: Sequence[Sequence[Sequence[float]]],
    *,
    n_estados: int = 3,
) -> ModeloHMM:
    """Entrena un HMM izquierda-derecha segmentando uniformemente las secuencias."""
    if not secuencias or n_estados < 1:
        raise ValueError("se requieren secuencias no vacías y al menos 1 estado")
    grupos = _agrupar_por_estado(secuencias, n_estados)
    estados = tuple(
        EstadoGaussiano(
            f"{etiqueta}_s{i}",
            *_estadisticas_segmento(grupo or grupos[max(0, i - 1)]),
        )
        for i, grupo in enumerate(grupos)
    )
    inicial = {e.nombre: (1.0 if i == 0 else 0.0) for i, e in enumerate(estados)}
    return ModeloHMM(estados, inicial, _transiciones_izquierda_derecha(estados))


@dataclass(frozen=True, slots=True)
class PrediccionHMM:
    """Resultado de clasificación acústica con confianza normalizada en [0, 1]."""

    etiqueta: str
    confianza: float


def _modelo_a_dict(modelo: ModeloHMM) -> dict[str, Any]:
    return {
        "estados": [
            {"nombre": e.nombre, "medias": list(e.medias), "varianzas": list(e.varianzas)}
            for e in modelo.estados
        ],
        "inicial": dict(modelo.inicial),
        "transicion": {k: dict(v) for k, v in modelo.transicion.items()},
    }


def _modelo_desde_dict(datos: Mapping[str, Any]) -> ModeloHMM:
    estados = tuple(
        EstadoGaussiano(
            str(e["nombre"]),
            tuple(float(x) for x in e["medias"]),
            tuple(float(x) for x in e["varianzas"]),
        )
        for e in datos["estados"]
    )
    inicial = {str(k): float(v) for k, v in datos["inicial"].items()}
    transicion = {
        str(k): {str(d): float(p) for d, p in v.items()} for k, v in datos["transicion"].items()
    }
    return ModeloHMM(estados, inicial, transicion)


@dataclass(frozen=True, slots=True)
class ClasificadorHMM:
    """Clasificador de palabras aisladas por máxima verosimilitud (Viterbi)."""

    modelos: Mapping[str, ModeloHMM]

    def puntuar(self, observaciones: Sequence[Sequence[float]]) -> dict[str, float]:
        return {
            etiqueta: viterbi(modelo, observaciones).log_probabilidad
            for etiqueta, modelo in self.modelos.items()
        }

    def predecir(self, observaciones: Sequence[Sequence[float]]) -> str:
        puntajes = self.puntuar(observaciones)
        return max(puntajes, key=lambda k: puntajes[k])

    def predecir_con_confianza(self, observaciones: Sequence[Sequence[float]]) -> PrediccionHMM:
        puntajes = self.puntuar(observaciones)
        n = max(1, len(observaciones))
        escalados = {k: v / n for k, v in puntajes.items()}
        mejor = max(escalados, key=lambda k: escalados[k])
        tope = escalados[mejor]
        pesos = {k: math.exp(max(-50.0, v - tope)) for k, v in escalados.items()}
        suma = sum(pesos.values())
        return PrediccionHMM(etiqueta=mejor, confianza=pesos[mejor] / suma if suma else 1.0)

    def a_dict(self) -> dict[str, Any]:
        return {k: _modelo_a_dict(m) for k, m in self.modelos.items()}

    @classmethod
    def desde_dict(cls, datos: Mapping[str, Any]) -> ClasificadorHMM:
        return cls({str(k): _modelo_desde_dict(v) for k, v in datos.items()})
