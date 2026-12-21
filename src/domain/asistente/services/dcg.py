# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/dcg.py
"""Gramáticas de Cláusulas Definidas (DCG) con unificación de rasgos (#269)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from src.domain.asistente.services.cfg import NodoSintactico, gramatica_pedidos, parsear_cfg
from src.domain.asistente.services.dialogo import Lexico
from src.domain.asistente.value_objects import PATRON_MEDIDA, Slots, leer_medida, sin_tildes

# Posición de cada papel en el catálogo (marrón, blanco).
_MAPA_PAPEL: Final[dict[str, int]] = {
    "marron": 0,
    "madera": 0,
    "natural": 0,
    "blanco": 1,
    "blancas": 1,
}


@dataclass(frozen=True, slots=True)
class RasgosPedido:
    """Estructura de rasgos unificados durante la evaluación DCG."""

    cantidad: int | None = None
    medida: str | None = None
    medida_fuera_de_catalogo: str | None = None
    papel: str | None = None
    manija: str | None = None
    logo: str | None = None
    colores: int | None = None
    conflictos: tuple[str, ...] = ()

    def a_slots(self) -> Slots:
        """Convierte los rasgos unificados al objeto de valor `Slots`."""
        return Slots(
            cantidad=self.cantidad,
            medida=self.medida,
            medida_fuera_de_catalogo=self.medida_fuera_de_catalogo,
            papel=self.papel,
            manija=self.manija,
            logo=self.logo,
            colores=self.colores,
            conflictos=self.conflictos,
        )


def _unificar_campo(
    actual: str | None,
    nuevo: str | None,
    campo: str,
    conflictos: list[str],
) -> str | None:
    if nuevo is None:
        return actual
    if actual is not None and actual != nuevo and campo not in conflictos:
        conflictos.append(campo)
        return actual
    return nuevo


def unificar_rasgos(a: RasgosPedido, b: RasgosPedido) -> RasgosPedido:
    """Unifica dos conjuntos de rasgos DCG registrando eventuales conflictos."""
    conflictos = list(dict.fromkeys((*a.conflictos, *b.conflictos)))
    return RasgosPedido(
        cantidad=a.cantidad if b.cantidad is None else b.cantidad,
        medida=_unificar_campo(a.medida, b.medida, "medida", conflictos),
        medida_fuera_de_catalogo=a.medida_fuera_de_catalogo or b.medida_fuera_de_catalogo,
        papel=_unificar_campo(a.papel, b.papel, "papel", conflictos),
        manija=_unificar_campo(a.manija, b.manija, "manija", conflictos),
        logo=_unificar_campo(a.logo, b.logo, "logo", conflictos),
        colores=a.colores if b.colores is None else b.colores,
        conflictos=tuple(conflictos),
    )


def _rasgos_de_papel(palabra: str, lexico: Lexico) -> RasgosPedido:
    posicion = _MAPA_PAPEL.get(sin_tildes(palabra.lower()))
    return RasgosPedido(papel=None if posicion is None else lexico.catalogo.papeles[posicion])


def _rasgos_de_atributo(atrib: str, negado: bool, lexico: Lexico) -> RasgosPedido:
    con_manija, sin_manija = lexico.catalogo.manijas
    sin_logo, con_logo = lexico.catalogo.logos
    limpio = sin_tildes(atrib.lower())
    if limpio in ("manija", "manijas", "asa"):
        return RasgosPedido(manija=sin_manija if negado else con_manija)
    if limpio in ("logo", "impresion"):
        return RasgosPedido(logo=sin_logo if negado else con_logo)
    return RasgosPedido()


def _rasgos_medida(valor: str, lexico: Lexico) -> RasgosPedido:
    coincidencia = PATRON_MEDIDA.search(valor.replace("\u00d7", "x"))
    medida = leer_medida(coincidencia) if coincidencia else None
    if medida is None:
        return RasgosPedido()
    catalogo = lexico.medida_del_catalogo(medida)
    if catalogo is not None:
        return RasgosPedido(medida=catalogo)
    return RasgosPedido(medida_fuera_de_catalogo=medida.texto())


def _mod_colores(valores: list[str], _nodo: NodoSintactico, lexico: Lexico) -> RasgosPedido:
    if "color" in sin_tildes(valores[2].lower()):
        return RasgosPedido(colores=int(valores[1]), logo=lexico.catalogo.logos[1])
    return RasgosPedido()


_Handler = Callable[[list[str], NodoSintactico, Lexico], RasgosPedido]

_MOD_HANDLERS: Final[dict[tuple[str, ...], _Handler]] = {
    ("MAT",): lambda v, _n, lx: _rasgos_de_papel(v[0], lx),
    ("MED",): lambda v, _n, lx: _rasgos_medida(v[0], lx),
    ("PREP_SIN", "ATRIB"): lambda v, _n, lx: _rasgos_de_atributo(v[1], True, lx),
    ("PREP_CON", "ATRIB"): lambda v, _n, lx: _rasgos_de_atributo(v[1], False, lx),
    ("PREP_CON", "NUM", "ATRIB"): _mod_colores,
    ("CONJ", "ATRIB"): lambda v, _n, lx: _rasgos_de_atributo(v[1], False, lx),
    ("CONJ", "MOD"): lambda _v, n, lx: evaluar_dcg(n.hijos[1], lx),
}


def _rasgos_de_mod(nodo: NodoSintactico, lexico: Lexico) -> RasgosPedido:
    simbolos = tuple(h.simbolo for h in nodo.hijos)
    handler = _MOD_HANDLERS.get(simbolos)
    if handler is None:
        return RasgosPedido()
    valores = [h.valor or "" for h in nodo.hijos]
    return handler(valores, nodo, lexico)


def evaluar_dcg(nodo: NodoSintactico, lexico: Lexico) -> RasgosPedido:
    """Evalúa composicionalmente las cláusulas definidas sobre un árbol sintáctico."""
    if nodo.simbolo == "CANTIDAD" and nodo.hijos and nodo.hijos[0].valor:
        return RasgosPedido(cantidad=int(nodo.hijos[0].valor))
    if nodo.simbolo == "MOD":
        return _rasgos_de_mod(nodo, lexico)
    acumulado = RasgosPedido()
    for hijo in nodo.hijos:
        acumulado = unificar_rasgos(acumulado, evaluar_dcg(hijo, lexico))
    return acumulado


def parsear_dcg(texto: str, lexico: Lexico) -> Slots | None:
    """Analiza `texto` con CFG+DCG y devuelve los `Slots` unificados o `None` si no aplica."""
    palabras = tuple(sin_tildes(texto.lower()).split())
    arboles = parsear_cfg(palabras, gramatica_pedidos())
    if not arboles:
        return None
    return evaluar_dcg(arboles[0], lexico).a_slots()
