# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/ir_vectorial.py
"""Modelo de espacio vectorial (TF-IDF y TF crudo) con ranking top-K (#274)."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domain.asistente.value_objects import raiz, sin_tildes


@dataclass(frozen=True, slots=True)
class DocumentoVectorial:
    """Documento indexable para recuperación en espacio vectorial."""

    id: str
    texto: str


@dataclass(frozen=True, slots=True)
class ResultadoVectorial:
    """Documento recuperado con su similitud coseno en [0, 1]."""

    id: str
    similitud: float


def _tokenizar_raices(texto: str) -> list[str]:
    limpio = re.sub(r"[^\w\s]", " ", sin_tildes(texto.lower()))
    return [raiz(p) for p in limpio.split() if p]


def _similitud_coseno(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    producto = sum(val * b[k] for k, val in a.items() if k in b)
    return producto / (na * nb)


def _vectorizar(
    tokens: Sequence[str],
    idf: Mapping[str, float],
    usar_idf: bool,
) -> dict[str, float]:
    conteo = Counter(tokens)
    if not usar_idf:
        return {t: float(c) for t, c in conteo.items()}
    return {t: float(c) * idf.get(t, 0.0) for t, c in conteo.items() if t in idf}


@dataclass(frozen=True, slots=True)
class MotorVectorial:
    """Motor de recuperación en espacio vectorial con similitud coseno."""

    idf: Mapping[str, float]
    vectores: Mapping[str, Mapping[str, float]]
    usar_idf: bool = True

    @classmethod
    def construir(
        cls,
        documentos: Sequence[DocumentoVectorial],
        *,
        usar_idf: bool = True,
    ) -> MotorVectorial:
        """Indexa una colección de documentos calculando pesos IDF suavizados."""
        n = len(documentos)
        tokens_por_doc = {d.id: _tokenizar_raices(d.texto) for d in documentos}
        df: Counter[str] = Counter()
        for toks in tokens_por_doc.values():
            df.update(set(toks))
        idf = {t: math.log((n + 1) / (freq + 1)) + 1.0 for t, freq in df.items()}
        vectores = {
            doc_id: _vectorizar(toks, idf, usar_idf) for doc_id, toks in tokens_por_doc.items()
        }
        return cls(idf=idf, vectores=vectores, usar_idf=usar_idf)

    def buscar(
        self,
        consulta: str,
        *,
        k: int = 3,
        umbral: float = 0.0,
    ) -> tuple[ResultadoVectorial, ...]:
        """Devuelve los top-K documentos ordenados por similitud coseno descendente."""
        if k < 1:
            raise ValueError("k debe ser >= 1")
        q_vec = _vectorizar(_tokenizar_raices(consulta), self.idf, self.usar_idf)
        puntajes = [
            ResultadoVectorial(doc_id, _similitud_coseno(q_vec, d_vec))
            for doc_id, d_vec in self.vectores.items()
        ]
        filtrados = [r for r in puntajes if r.similitud > umbral]
        filtrados.sort(key=lambda r: (-r.similitud, r.id))
        return tuple(filtrados[:k])


@dataclass(frozen=True, slots=True)
class ClasificadorKNN:
    """Clasificador basado en k vecinos más cercanos sobre similitud coseno TF-IDF."""

    motor: MotorVectorial
    etiquetas: Mapping[str, str]
    k: int = 5

    @classmethod
    def entrenar(
        cls,
        ejemplos: Sequence[tuple[str, str]],
        *,
        k: int = 5,
        usar_idf: bool = True,
    ) -> ClasificadorKNN:
        """Construye el índice vectorial a partir de pares `(texto, etiqueta)`."""
        if k < 1:
            raise ValueError("k debe ser >= 1")
        docs = [DocumentoVectorial(str(i), texto) for i, (texto, _) in enumerate(ejemplos)]
        etiquetas = {str(i): clase for i, (_, clase) in enumerate(ejemplos)}
        return cls(
            motor=MotorVectorial.construir(docs, usar_idf=usar_idf),
            etiquetas=etiquetas,
            k=k,
        )

    def predecir_con_confianza(self, texto: str, *, respaldo: str = "otro") -> tuple[str, float]:
        """Devuelve `(etiqueta, confianza)` ponderando votos por similitud coseno."""
        if not self.etiquetas:
            raise ValueError("el clasificador no tiene ejemplos entrenados")
        vecinos = self.motor.buscar(texto, k=self.k, umbral=0.0)
        if not vecinos:
            return respaldo, 0.0
        votos: dict[str, float] = {}
        for vecino in vecinos:
            clase = self.etiquetas[vecino.id]
            votos[clase] = votos.get(clase, 0.0) + vecino.similitud
        total = sum(votos.values())
        elegida = max(sorted(votos), key=lambda c: votos[c])
        return elegida, (votos[elegida] / total if total > 0 else 0.0)

    def predecir_con_umbral(
        self,
        texto: str,
        *,
        umbral: float = 0.60,
        respaldo: str = "otro",
    ) -> str:
        """Devuelve la etiqueta predicha si `confianza >= umbral`; si no, `respaldo`."""
        if not 0.0 <= umbral <= 1.0:
            raise ValueError("umbral debe estar en [0.0, 1.0]")
        clase, conf = self.predecir_con_confianza(texto, respaldo=respaldo)
        return clase if conf >= umbral else respaldo

    def predecir(self, texto: str) -> str:
        """Devuelve la etiqueta ganadora por voto ponderado de los k vecinos."""
        return self.predecir_con_confianza(texto)[0]
