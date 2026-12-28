# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/ngrams.py
"""Modelos basados en n-grams: clasificación estadística y generación de frases (#271)."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domain.asistente.value_objects import sin_tildes

INICIO = "<s>"
FIN = "</s>"


def _tokenizar(texto: str) -> tuple[str, ...]:
    return tuple(sin_tildes(texto.lower()).split())


def _con_bordes(tokens: Sequence[str], n: int) -> tuple[str, ...]:
    return (INICIO,) * max(1, n - 1) + tuple(tokens) + (FIN,)


@dataclass(frozen=True, slots=True)
class ModeloNGram:
    """Modelo de lenguaje de orden `n` con suavizado Laplace (Add-k)."""

    n: int
    k_suavizado: float
    conteos_ngrama: Mapping[tuple[str, ...], int]
    conteos_contexto: Mapping[tuple[str, ...], int]
    vocabulario: frozenset[str]
    transiciones: Mapping[tuple[str, ...], tuple[tuple[str, int], ...]]

    @classmethod
    def entrenar(
        cls,
        oraciones: Sequence[str],
        *,
        n: int = 2,
        k_suavizado: float = 1.0,
    ) -> ModeloNGram:
        """Entrena un modelo de `n`-gramas sobre una lista de oraciones."""
        if n < 1:
            raise ValueError("el orden n debe ser >= 1")
        if k_suavizado <= 0:
            raise ValueError("k_suavizado debe ser > 0")
        ngramas: Counter[tuple[str, ...]] = Counter()
        contextos: Counter[tuple[str, ...]] = Counter()
        vocab: set[str] = {FIN}
        sig_por_ctx: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)

        for oracion in oraciones:
            tokens = _tokenizar(oracion)
            vocab.update(tokens)
            sec = _con_bordes(tokens, n)
            ancho_ctx = n - 1
            for i in range(ancho_ctx, len(sec)):
                ctx = sec[i - ancho_ctx : i]
                pal = sec[i]
                ngramas[(*ctx, pal)] += 1
                contextos[ctx] += 1
                sig_por_ctx[ctx][pal] += 1

        trans = {ctx: tuple(sorted(cont.items())) for ctx, cont in sig_por_ctx.items()}
        return cls(
            n=n,
            k_suavizado=k_suavizado,
            conteos_ngrama=dict(ngramas),
            conteos_contexto=dict(contextos),
            vocabulario=frozenset(vocab),
            transiciones=trans,
        )

    def probabilidad(self, contexto: tuple[str, ...], palabra: str) -> float:
        """Probabilidad condicional suavizada P(palabra | contexto)."""
        v = max(1, len(self.vocabulario))
        num = self.conteos_ngrama.get((*contexto, palabra), 0) + self.k_suavizado
        den = self.conteos_contexto.get(contexto, 0) + self.k_suavizado * v
        return num / den

    def log_probabilidad(self, texto: str) -> float:
        """Suma de log-probabilidades de los n-gramas de `texto`."""
        sec = _con_bordes(_tokenizar(texto), self.n)
        ancho = self.n - 1
        total = 0.0
        for i in range(ancho, len(sec)):
            ctx = sec[i - ancho : i]
            total += math.log(self.probabilidad(ctx, sec[i]))
        return total

    def perplejidad(self, texto: str) -> float:
        """Perplejidad del modelo sobre `texto`."""
        sec = _con_bordes(_tokenizar(texto), self.n)
        pasos = max(1, len(sec) - (self.n - 1))
        return math.exp(-self.log_probabilidad(texto) / pasos)


@dataclass(frozen=True, slots=True)
class ClasificadorNGrams:
    """Clasificador Bayes ingenuo basado en modelos de n-grams por clase."""

    modelos: Mapping[str, ModeloNGram]
    log_priors: Mapping[str, float]

    @classmethod
    def entrenar(
        cls,
        ejemplos: Sequence[tuple[str, str]],
        *,
        n: int = 2,
        k_suavizado: float = 1.0,
    ) -> ClasificadorNGrams:
        """Entrena un clasificador a partir de pares `(texto, clase)`."""
        por_clase: dict[str, list[str]] = defaultdict(list)
        for texto, clase in ejemplos:
            por_clase[clase].append(texto)
        total = max(1, len(ejemplos))
        modelos = {
            clase: ModeloNGram.entrenar(textos, n=n, k_suavizado=k_suavizado)
            for clase, textos in por_clase.items()
        }
        priors = {clase: math.log(len(textos) / total) for clase, textos in por_clase.items()}
        return cls(modelos=modelos, log_priors=priors)

    def puntuar(self, texto: str) -> dict[str, float]:
        """Devuelve el puntaje logarítmico para cada clase."""
        return {
            clase: self.log_priors[clase] + modelo.log_probabilidad(texto)
            for clase, modelo in self.modelos.items()
        }

    def probabilidades(self, texto: str) -> dict[str, float]:
        """Probabilidades posteriores normalizadas vía softmax estable sobre los log-puntajes."""
        puntajes = self.puntuar(texto)
        if not puntajes:
            return {}
        maximo = max(puntajes.values())
        exps = {clase: math.exp(valor - maximo) for clase, valor in puntajes.items()}
        total = sum(exps.values())
        return {clase: valor / total for clase, valor in exps.items()}

    def predecir_con_confianza(self, texto: str) -> tuple[str, float]:
        """Devuelve `(clase, confianza)` con desempate determinista por nombre de clase."""
        probs = self.probabilidades(texto)
        if not probs:
            raise ValueError("el clasificador no tiene clases entrenadas")
        elegida = max(sorted(probs), key=lambda c: probs[c])
        return elegida, probs[elegida]

    def predecir_con_umbral(
        self,
        texto: str,
        *,
        umbral: float = 0.60,
        respaldo: str = "otro",
    ) -> str:
        """Devuelve la clase predicha si supera `umbral`; si no, `respaldo`."""
        if not 0.0 <= umbral <= 1.0:
            raise ValueError("umbral debe estar en [0.0, 1.0]")
        clase, confianza = self.predecir_con_confianza(texto)
        return clase if confianza >= umbral else respaldo

    def predecir(self, texto: str) -> str:
        """Devuelve la clase con mayor puntaje posterior logarítmico."""
        return self.predecir_con_confianza(texto)[0]


def generar_frase(
    modelo: ModeloNGram,
    *,
    semilla: int = 42,
    maximo_tokens: int = 12,
) -> str:
    """Genera una frase determinista muestreando transiciones de n-grams."""
    rng = random.Random(semilla)
    ctx = (INICIO,) * max(0, modelo.n - 1)
    salida: list[str] = []
    for _ in range(maximo_tokens):
        candidatos = modelo.transiciones.get(ctx)
        if not candidatos:
            break
        palabras = [p for p, _ in candidatos]
        pesos = [c for _, c in candidatos]
        elegida = rng.choices(palabras, weights=pesos, k=1)[0]
        if elegida == FIN:
            break
        salida.append(elegida)
        if modelo.n > 1:
            ctx = (*ctx[1:], elegida)
    return " ".join(salida)
