# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gramáticas de Cláusulas Definidas (DCG) con unificación de rasgos (#269)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from application.asistente.gateways.cfg import NodoSintactico, gramatica_pedidos, parsear_cfg
from domain.asistente.services import medida_del_catalogo
from domain.asistente.value_objects import PATRON_MEDIDA, Slots, leer_medida, sin_tildes
from domain.catalogo.value_objects import LOGOS, MANIJAS, PAPELES

_MARRON, _BLANCO = PAPELES
_CON_MANIJA, _SIN_MANIJA = MANIJAS
_SIN_LOGO, _CON_LOGO = LOGOS

_MAPA_PAPEL: Final[dict[str, str]] = {
    "marron": _MARRON,
    "madera": _MARRON,
    "natural": _MARRON,
    "blanco": _BLANCO,
    "blancas": _BLANCO,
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


def _rasgos_de_atributo(atrib: str, negado: bool) -> RasgosPedido:
    limpio = sin_tildes(atrib.lower())
    if limpio in ("manija", "manijas", "asa"):
        return RasgosPedido(manija=_SIN_MANIJA if negado else _CON_MANIJA)
    if limpio in ("logo", "impresion"):
        return RasgosPedido(logo=_SIN_LOGO if negado else _CON_LOGO)
    return RasgosPedido()


def _rasgos_medida(valor: str) -> RasgosPedido:
    coincidencia = PATRON_MEDIDA.search(valor.replace("\u00d7", "x"))
    medida = leer_medida(coincidencia) if coincidencia else None
    if medida is None:
        return RasgosPedido()
    catalogo = medida_del_catalogo(medida)
    if catalogo is not None:
        return RasgosPedido(medida=catalogo)
    return RasgosPedido(medida_fuera_de_catalogo=medida.texto())


def _mod_colores(valores: list[str], _nodo: NodoSintactico) -> RasgosPedido:
    if "color" in sin_tildes(valores[2].lower()):
        return RasgosPedido(colores=int(valores[1]), logo=_CON_LOGO)
    return RasgosPedido()


_MOD_HANDLERS: Final[dict[tuple[str, ...], Callable[[list[str], NodoSintactico], RasgosPedido]]] = {
    ("MAT",): lambda v, _n: RasgosPedido(papel=_MAPA_PAPEL.get(sin_tildes(v[0].lower()))),
    ("MED",): lambda v, _n: _rasgos_medida(v[0]),
    ("PREP_SIN", "ATRIB"): lambda v, _n: _rasgos_de_atributo(v[1], negado=True),
    ("PREP_CON", "ATRIB"): lambda v, _n: _rasgos_de_atributo(v[1], negado=False),
    ("PREP_CON", "NUM", "ATRIB"): _mod_colores,
    ("CONJ", "ATRIB"): lambda v, _n: _rasgos_de_atributo(v[1], negado=False),
    ("CONJ", "MOD"): lambda _v, n: evaluar_dcg(n.hijos[1]),
}


def _rasgos_de_mod(nodo: NodoSintactico) -> RasgosPedido:
    simbolos = tuple(h.simbolo for h in nodo.hijos)
    handler = _MOD_HANDLERS.get(simbolos)
    if handler is None:
        return RasgosPedido()
    valores = [h.valor or "" for h in nodo.hijos]
    return handler(valores, nodo)


def evaluar_dcg(nodo: NodoSintactico) -> RasgosPedido:
    """Evalúa composicionalmente las cláusulas definidas sobre un árbol sintáctico."""
    if nodo.simbolo == "CANTIDAD" and nodo.hijos and nodo.hijos[0].valor:
        return RasgosPedido(cantidad=int(nodo.hijos[0].valor))
    if nodo.simbolo == "MOD":
        return _rasgos_de_mod(nodo)
    acumulado = RasgosPedido()
    for hijo in nodo.hijos:
        acumulado = unificar_rasgos(acumulado, evaluar_dcg(hijo))
    return acumulado


def parsear_dcg(texto: str) -> Slots | None:
    """Analiza `texto` con CFG+DCG y devuelve los `Slots` unificados o `None` si no aplica."""
    palabras = tuple(sin_tildes(texto.lower()).split())
    arboles = parsear_cfg(palabras, gramatica_pedidos())
    if not arboles:
        return None
    return evaluar_dcg(arboles[0]).a_slots()
