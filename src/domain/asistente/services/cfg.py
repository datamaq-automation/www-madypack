# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/cfg.py
"""Parser Earley para Gramáticas Independientes del Contexto (CFG) y léxico formal (#268)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from src.domain.asistente.value_objects import sin_tildes


@dataclass(frozen=True, slots=True)
class ProduccionCFG:
    """Regla `izq -> der` de una gramática independiente del contexto."""

    izq: str
    der: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class NodoSintactico:
    """Árbol de derivación generado por el parser CFG."""

    simbolo: str
    hijos: tuple[NodoSintactico, ...] = ()
    valor: str | None = None

    def hojas(self) -> tuple[str, ...]:
        """Devuelve los terminales en orden de lectura."""
        if self.valor is not None and not self.hijos:
            return (self.valor,)
        salida: list[str] = []
        for hijo in self.hijos:
            salida.extend(hijo.hojas())
        return tuple(salida)


@dataclass(frozen=True, slots=True)
class GramaticaCFG:
    """Gramática CFG con símbolo inicial, producciones y léxico de preterminales."""

    inicio: str
    producciones: tuple[ProduccionCFG, ...]
    lexico: Mapping[str, frozenset[str]]

    def reglas_de(self, no_terminal: str) -> tuple[ProduccionCFG, ...]:
        """Producciones cuyo lado izquierdo es `no_terminal`."""
        return tuple(p for p in self.producciones if p.izq == no_terminal)

    def es_terminal(self, simbolo: str) -> bool:
        """Indica si `simbolo` es una categoría preterminal del léxico."""
        return simbolo in self.lexico

    def acepta_token(self, preterminal: str, token: str) -> bool:
        """Comprueba si `token` pertenece a `preterminal` (o coincide con dígitos/medida)."""
        limpio = sin_tildes(token.lower())
        if preterminal == "NUM":
            return limpio.isdigit()
        if preterminal == "MED":
            return "x" in limpio and any(c.isdigit() for c in limpio)
        return limpio in self.lexico.get(preterminal, frozenset())


LEXICO_PEDIDOS: Final[dict[str, frozenset[str]]] = {
    "VERBO": frozenset({"quiero", "necesito", "cotizar", "busco", "pedir"}),
    "DET": frozenset({"un", "una", "unas", "unos", "la", "las", "el", "los"}),
    "PROD": frozenset({"bolsa", "bolsas"}),
    "MAT": frozenset({"kraft", "papel", "madera", "marron", "natural", "blanco", "blancas"}),
    "PREP_CON": frozenset({"con", "de", "a"}),
    "PREP_SIN": frozenset({"sin"}),
    "ATRIB": frozenset({"manija", "manijas", "asa", "logo", "impresion", "colores", "color"}),
    "CONJ": frozenset({"y", "e"}),
    "NUM": frozenset(),
    "MED": frozenset(),
}

PRODUCCIONES_PEDIDOS: Final[tuple[ProduccionCFG, ...]] = (
    ProduccionCFG("S", ("VERBO", "PEDIDO")),
    ProduccionCFG("S", ("PEDIDO",)),
    ProduccionCFG("PEDIDO", ("CANTIDAD", "NP")),
    ProduccionCFG("PEDIDO", ("NP",)),
    ProduccionCFG("CANTIDAD", ("NUM",)),
    ProduccionCFG("NP", ("DET", "PROD", "MODS")),
    ProduccionCFG("NP", ("PROD", "MODS")),
    ProduccionCFG("NP", ("DET", "PROD")),
    ProduccionCFG("NP", ("PROD",)),
    ProduccionCFG("MODS", ("MOD", "MODS")),
    ProduccionCFG("MODS", ("MOD",)),
    ProduccionCFG("MOD", ("MAT",)),
    ProduccionCFG("MOD", ("MED",)),
    ProduccionCFG("MOD", ("PREP_CON", "ATRIB")),
    ProduccionCFG("MOD", ("PREP_CON", "NUM", "ATRIB")),
    ProduccionCFG("MOD", ("PREP_SIN", "ATRIB")),
    ProduccionCFG("MOD", ("CONJ", "ATRIB")),
    ProduccionCFG("MOD", ("CONJ", "MOD")),
)


def gramatica_pedidos() -> GramaticaCFG:
    """Devuelve la gramática CFG formal para enunciados de pedido."""
    return GramaticaCFG(
        inicio="S",
        producciones=PRODUCCIONES_PEDIDOS,
        lexico=LEXICO_PEDIDOS,
    )


@dataclass(frozen=True, slots=True)
class _EstadoEarley:
    regla: ProduccionCFG
    punto: int
    origen: int
    hijos: tuple[NodoSintactico, ...] = ()

    @property
    def completo(self) -> bool:
        return self.punto >= len(self.regla.der)

    @property
    def siguiente(self) -> str | None:
        return None if self.completo else self.regla.der[self.punto]

    def clave(self) -> tuple[ProduccionCFG, int, int]:
        return (self.regla, self.punto, self.origen)


def _agregar_estado(
    tabla: list[list[_EstadoEarley]],
    vistos: list[set[tuple[ProduccionCFG, int, int]]],
    pos: int,
    estado: _EstadoEarley,
) -> None:
    clave = estado.clave()
    if clave not in vistos[pos]:
        vistos[pos].add(clave)
        tabla[pos].append(estado)


def _completar(
    tabla: list[list[_EstadoEarley]],
    vistos: list[set[tuple[ProduccionCFG, int, int]]],
    pos: int,
    est: _EstadoEarley,
) -> None:
    nodo = NodoSintactico(est.regla.izq, est.hijos)
    for prev in list(tabla[est.origen]):
        if prev.siguiente == est.regla.izq:
            nuevo = _EstadoEarley(prev.regla, prev.punto + 1, prev.origen, (*prev.hijos, nodo))
            _agregar_estado(tabla, vistos, pos, nuevo)


def _procesar_estado(
    tabla: list[list[_EstadoEarley]],
    vistos: list[set[tuple[ProduccionCFG, int, int]]],
    tokens: Sequence[str],
    gram: GramaticaCFG,
    pos: int,
    est: _EstadoEarley,
) -> None:
    sig = est.siguiente
    if sig is None:
        _completar(tabla, vistos, pos, est)
        return
    if gram.es_terminal(sig):
        if pos < len(tokens) and gram.acepta_token(sig, tokens[pos]):
            hoja = NodoSintactico(sig, (), tokens[pos])
            _agregar_estado(
                tabla,
                vistos,
                pos + 1,
                _EstadoEarley(est.regla, est.punto + 1, est.origen, (*est.hijos, hoja)),
            )
        return
    for regla in gram.reglas_de(sig):
        _agregar_estado(tabla, vistos, pos, _EstadoEarley(regla, 0, pos))


def parsear_cfg(
    tokens: Sequence[str],
    gramatica: GramaticaCFG | None = None,
) -> tuple[NodoSintactico, ...]:
    """Ejecuta el algoritmo de Earley y devuelve los árboles sintácticos completos."""
    gram = gramatica or gramatica_pedidos()
    n = len(tokens)
    tabla: list[list[_EstadoEarley]] = [[] for _ in range(n + 1)]
    vistos: list[set[tuple[ProduccionCFG, int, int]]] = [set() for _ in range(n + 1)]

    for regla in gram.reglas_de(gram.inicio):
        _agregar_estado(tabla, vistos, 0, _EstadoEarley(regla, 0, 0))

    for i in range(n + 1):
        idx = 0
        while idx < len(tabla[i]):
            _procesar_estado(tabla, vistos, tokens, gram, i, tabla[i][idx])
            idx += 1

    return tuple(
        NodoSintactico(e.regla.izq, e.hijos)
        for e in tabla[n]
        if e.completo and e.regla.izq == gram.inicio and e.origen == 0
    )
