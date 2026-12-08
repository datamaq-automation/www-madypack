# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preguntas frecuentes por TF-IDF con similitud coseno (SPEC 20, §5). Biblioteca estándar.

Cada pregunta frecuente tiene un id y una o más formas de preguntarla. Se normalizan y se llevan
a raíces como el resto del asistente; cada forma es un documento. Un mensaje se compara con todos
y gana el de mayor similitud si supera el umbral. Por debajo, no hay respuesta: el diálogo
repregunta o deriva. El contenido (preguntas y respuestas) es texto público: lo aprueba el dueño.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from domain.asistente.morfologia import raiz
from domain.asistente.normalizacion import TextoNormalizado, normalizar

UMBRAL_POR_DEFECTO: Final = 0.5
# Palabras que no distinguen una pregunta de otra. «bolsa» está en casi todas las del sitio.
_TEXTO_VACIAS: Final = (
    "a al como con cual cuales cuanto de del el en es hay la las lo los me mi para por que "
    "se si su sus tienen tiene un una uno y yo hola buenas buen dia tarde noche quiero "
    "quisiera saber necesito consulta pregunta bolsa son esta estan ser"
)
_VACIAS: Final = frozenset(_TEXTO_VACIAS.split())


_RAICES_VACIAS: Final = frozenset(raiz(p) for p in _VACIAS)


@dataclass(frozen=True, slots=True)
class PreguntaFrecuente:
    id: str
    formas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Coincidencia:
    id: str
    similitud: float


def terminos(texto: TextoNormalizado) -> list[str]:
    """Raíces del texto sin palabras vacías (comparadas por raíz: «cuantas» es «cuanto»)."""
    raices = (raiz(p) for p in texto.palabras if p.isalpha())
    return [r for r in raices if r not in _RAICES_VACIAS]


class IndiceFaq:
    def __init__(
        self, preguntas: Sequence[PreguntaFrecuente], umbral: float = UMBRAL_POR_DEFECTO
    ) -> None:
        _validar(preguntas, umbral)
        self._umbral = umbral
        documentos = _documentos(preguntas)
        frecuencia = Counter(t for _, ts in documentos for t in set(ts))
        total = len(documentos)
        self._idf = {t: math.log((1 + total) / (1 + df)) + 1 for t, df in frecuencia.items()}
        self._documentos = [(id_, self._vector(ts)) for id_, ts in documentos]

    def buscar(self, texto: TextoNormalizado) -> Coincidencia | None:
        consulta = self._vector(terminos(texto))
        if not consulta:
            return None
        mejor: Coincidencia | None = None
        for id_, vector in self._documentos:
            similitud = _coseno(consulta, vector)
            if mejor is None or similitud > mejor.similitud:
                mejor = Coincidencia(id_, similitud)
        return mejor if mejor is not None and mejor.similitud >= self._umbral else None

    def _vector(self, ts: Iterable[str]) -> dict[str, float]:
        cuenta = Counter(t for t in ts if t in self._idf)
        return {t: n * self._idf[t] for t, n in cuenta.items()}


def _validar(preguntas: Sequence[PreguntaFrecuente], umbral: float) -> None:
    if not 0 < umbral <= 1:
        raise ValueError(f"umbral fuera de (0, 1]: {umbral}")
    ids = [p.id for p in preguntas]
    if len(set(ids)) != len(ids):
        raise ValueError("hay ids de preguntas frecuentes repetidos")


def _documentos(preguntas: Sequence[PreguntaFrecuente]) -> list[tuple[str, list[str]]]:
    """Una entrada por forma de preguntar, sin las que quedan vacías tras filtrar."""
    documentos = [(p.id, terminos(normalizar(f))) for p in preguntas for f in p.formas]
    return [(id_, ts) for id_, ts in documentos if ts]


def _coseno(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    producto = sum(v * b.get(t, 0.0) for t, v in a.items())
    normas = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return producto / normas if normas else 0.0
