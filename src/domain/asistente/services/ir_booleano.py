# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/ir_booleano.py
"""Modelo de claves booleanas con índice invertido y parser Shunting-yard (#273)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from src.domain.asistente.value_objects import sin_tildes

_PRECEDENCIA: Final[dict[str, int]] = {"OR": 1, "AND": 2, "NOT": 3}
_OPERADORES: Final = frozenset(_PRECEDENCIA)
_TOKEN_CONSULTA: Final = re.compile(r"\(|\)|[^\s()]+")


@dataclass(frozen=True, slots=True)
class DocumentoIR:
    """Documento indexable para recuperación de información."""

    id: str
    texto: str


def _terminos_doc(texto: str) -> tuple[str, ...]:
    limpio = re.sub(r"[^\w\s]", " ", sin_tildes(texto.lower()))
    return tuple(p for p in limpio.split() if p)


def _tokenizar_consulta(consulta: str) -> tuple[str, ...]:
    tokens: list[str] = []
    for bruto in _TOKEN_CONSULTA.findall(consulta):
        upper = bruto.upper()
        if upper in _OPERADORES or bruto in ("(", ")"):
            tokens.append(upper)
        else:
            tokens.append(sin_tildes(bruto.lower()))
    return tuple(tokens)


def _vaciar_operador(salida: list[str], pila: list[str], op: str) -> None:
    while pila and pila[-1] != "(" and _PRECEDENCIA.get(pila[-1], 0) >= _PRECEDENCIA[op]:
        if op == "NOT" and pila[-1] == "NOT":
            break
        salida.append(pila.pop())
    pila.append(op)


def _cerrar_parentesis(salida: list[str], pila: list[str]) -> None:
    while pila and pila[-1] != "(":
        salida.append(pila.pop())
    if not pila:
        raise ValueError("paréntesis desbalanceados en consulta booleana")
    pila.pop()


def a_posfija(consulta: str) -> tuple[str, ...]:
    """Convierte una consulta booleana infija (`AND`, `OR`, `NOT`, paréntesis) a RPN."""
    tokens = _tokenizar_consulta(consulta)
    if not tokens:
        return ()
    salida: list[str] = []
    pila: list[str] = []
    for tok in tokens:
        if tok == "(":
            pila.append(tok)
        elif tok == ")":
            _cerrar_parentesis(salida, pila)
        elif tok in _OPERADORES:
            _vaciar_operador(salida, pila, tok)
        else:
            salida.append(tok)
    while pila:
        tope = pila.pop()
        if tope == "(":
            raise ValueError("paréntesis desbalanceados en consulta booleana")
        salida.append(tope)
    return tuple(salida)


def _aplicar_op(op: str, pila: list[frozenset[str]], universo: frozenset[str]) -> None:
    if op == "NOT":
        if not pila:
            raise ValueError("operador NOT sin operando")
        pila.append(universo - pila.pop())
        return
    if len(pila) < 2:
        raise ValueError(f"operador {op} requiere dos operandos")
    der = pila.pop()
    izq = pila.pop()
    pila.append(izq & der if op == "AND" else izq | der)


@dataclass(frozen=True, slots=True)
class IndiceBooleano:
    """Índice invertido para consultas booleanas exactas."""

    postings: Mapping[str, frozenset[str]]
    universo: frozenset[str]

    @classmethod
    def construir(cls, documentos: Sequence[DocumentoIR]) -> IndiceBooleano:
        """Construye el índice invertido a partir de una colección de documentos."""
        tabla: dict[str, set[str]] = defaultdict(set)
        ids: set[str] = set()
        for doc in documentos:
            ids.add(doc.id)
            for termino in _terminos_doc(doc.texto):
                tabla[termino].add(doc.id)
        return cls(
            postings={k: frozenset(v) for k, v in tabla.items()},
            universo=frozenset(ids),
        )

    def buscar(self, consulta: str) -> tuple[str, ...]:
        """Evalúa una consulta booleana y devuelve los IDs ordenados."""
        rpn = a_posfija(consulta)
        if not rpn:
            return ()
        pila: list[frozenset[str]] = []
        for tok in rpn:
            if tok in _OPERADORES:
                _aplicar_op(tok, pila, self.universo)
            else:
                pila.append(self.postings.get(tok, frozenset()))
        if len(pila) != 1:
            raise ValueError("consulta booleana mal formada")
        return tuple(sorted(pila[0]))
