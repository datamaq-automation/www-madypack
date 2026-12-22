# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/tools/aula_taller_mlp.py
"""Perceptrón multicapa (MLP) mínimo en Python puro para docencia en aula-taller."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domain.asistente.services.ir_vectorial import (
    DocumentoVectorial,
    MotorVectorial,
    _tokenizar_raices,
    _vectorizar,
)
from src.domain.asistente.services.pcfg_evaluacion import (
    ResultadoEvaluacion,
    evaluar_clasificacion,
)


def _softmax(logits: Sequence[float]) -> list[float]:
    if not logits:
        return []
    maximo = max(logits)
    exps = [math.exp(max(min(x - maximo, 50.0), -50.0)) for x in logits]
    total = sum(exps) or 1.0
    return [e / total for e in exps]


def _vector_denso_l2(
    pesos: Mapping[str, float], indice: Mapping[str, int], dim: int
) -> list[float]:
    vec = [0.0] * dim
    norma_cuad = 0.0
    for term, val in pesos.items():
        pos = indice.get(term)
        if pos is not None:
            vec[pos] = val
            norma_cuad += val * val
    if norma_cuad > 0.0:
        inv = 1.0 / math.sqrt(norma_cuad)
        for i in range(dim):
            vec[i] *= inv
    return vec


@dataclass(frozen=True, slots=True)
class PerceptronMulticapa:
    """MLP de 1 capa oculta (tanh + softmax) sobre vectores TF-IDF L2."""

    vocabulario: tuple[str, ...]
    idf: Mapping[str, float]
    etiquetas: tuple[str, ...]
    w1: tuple[tuple[float, ...], ...]
    b1: tuple[float, ...]
    w2: tuple[tuple[float, ...], ...]
    b2: tuple[float, ...]

    def _vectorizar_texto(self, texto: str) -> list[float]:
        indice = {t: i for i, t in enumerate(self.vocabulario)}
        pesos = _vectorizar(_tokenizar_raices(texto), self.idf, True)
        return _vector_denso_l2(pesos, indice, len(self.vocabulario))

    def _forward(self, x: Sequence[float]) -> tuple[list[float], list[float]]:
        oculta = [
            math.tanh(sum(w * xi for w, xi in zip(fila, x, strict=True)) + b)
            for fila, b in zip(self.w1, self.b1, strict=True)
        ]
        logits = [
            sum(w * hi for w, hi in zip(fila, oculta, strict=True)) + b
            for fila, b in zip(self.w2, self.b2, strict=True)
        ]
        return oculta, _softmax(logits)

    @classmethod
    def entrenar(
        cls,
        ejemplos: Sequence[tuple[str, str]],
        *,
        ocultas: int = 16,
        epocas: int = 60,
        tasa: float = 0.25,
        semilla: int = 42,
    ) -> PerceptronMulticapa:
        """Entrena un MLP determinista por retropropagación con descenso por gradiente."""
        if not ejemplos:
            raise ValueError("ejemplos no puede estar vacío")
        docs = [DocumentoVectorial(id=str(i), texto=t) for i, (t, _) in enumerate(ejemplos)]
        motor = MotorVectorial.construir(docs)
        vocab = tuple(sorted(motor.idf))
        indice = {t: i for i, t in enumerate(vocab)}
        dim = len(vocab)
        etiquetas = tuple(sorted({etiq for _, etiq in ejemplos}))
        mapa_y = {e: i for i, e in enumerate(etiquetas)}
        xs = [_vector_denso_l2(motor.vectores[str(i)], indice, dim) for i in range(len(ejemplos))]
        ys = [mapa_y[etiq] for _, etiq in ejemplos]

        rng = random.Random(semilla)
        escala1 = 0.2
        escala2 = 0.2
        w1 = [[rng.uniform(-escala1, escala1) for _ in range(dim)] for _ in range(ocultas)]
        b1 = [0.0] * ocultas
        w2 = [
            [rng.uniform(-escala2, escala2) for _ in range(ocultas)] for _ in range(len(etiquetas))
        ]
        b2 = [0.0] * len(etiquetas)

        orden = list(range(len(ejemplos)))
        for _ in range(epocas):
            rng.shuffle(orden)
            for idx in orden:
                x = xs[idx]
                y_real = ys[idx]
                h = [
                    math.tanh(sum(w * xi for w, xi in zip(w1[j], x, strict=True)) + b1[j])
                    for j in range(ocultas)
                ]
                logits = [
                    sum(w * hj for w, hj in zip(w2[c], h, strict=True)) + b2[c]
                    for c in range(len(etiquetas))
                ]
                probs = _softmax(logits)
                d_out = [probs[c] - (1.0 if c == y_real else 0.0) for c in range(len(etiquetas))]
                d_h = [
                    (1.0 - h[j] * h[j]) * sum(d_out[c] * w2[c][j] for c in range(len(etiquetas)))
                    for j in range(ocultas)
                ]
                for c in range(len(etiquetas)):
                    grad_c = tasa * d_out[c]
                    b2[c] -= grad_c
                    for j in range(ocultas):
                        w2[c][j] -= grad_c * h[j]
                for j in range(ocultas):
                    grad_j = tasa * d_h[j]
                    b1[j] -= grad_j
                    for i in range(dim):
                        if x[i] != 0.0:
                            w1[j][i] -= grad_j * x[i]

        return cls(
            vocabulario=vocab,
            idf=dict(motor.idf),
            etiquetas=etiquetas,
            w1=tuple(tuple(f) for f in w1),
            b1=tuple(b1),
            w2=tuple(tuple(f) for f in w2),
            b2=tuple(b2),
        )

    def predecir_con_confianza(self, texto: str) -> tuple[str, float]:
        """Devuelve (etiqueta, probabilidad_softmax) para un texto."""
        _, probs = self._forward(self._vectorizar_texto(texto))
        mejor = max(range(len(self.etiquetas)), key=lambda i: probs[i])
        return self.etiquetas[mejor], probs[mejor]

    def predecir(self, texto: str) -> str:
        """Devuelve la etiqueta con mayor probabilidad."""
        return self.predecir_con_confianza(texto)[0]


def evaluar_kfold_mlp(
    ejemplos: Sequence[tuple[str, str]],
    *,
    k_pliegues: int = 5,
    ocultas: int = 16,
    epocas: int = 60,
    tasa: float = 0.25,
) -> ResultadoEvaluacion:
    """Validación cruzada k-fold determinista sobre PerceptronMulticapa."""
    if k_pliegues < 2:
        raise ValueError("k_pliegues debe ser al menos 2")
    if len(ejemplos) < k_pliegues:
        raise ValueError("se requieren al menos k_pliegues ejemplos")
    pliegues: list[list[tuple[str, str]]] = [[] for _ in range(k_pliegues)]
    for idx, ejemplo in enumerate(ejemplos):
        pliegues[idx % k_pliegues].append(ejemplo)
    reales: list[str] = []
    predichas: list[str] = []
    for indice_val in range(k_pliegues):
        entrenamiento = [e for i, p in enumerate(pliegues) if i != indice_val for e in p]
        modelo = PerceptronMulticapa.entrenar(
            entrenamiento, ocultas=ocultas, epocas=epocas, tasa=tasa
        )
        for texto, etiqueta in pliegues[indice_val]:
            reales.append(etiqueta)
            predichas.append(modelo.predecir(texto))
    return evaluar_clasificacion(reales, predichas)
