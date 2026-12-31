# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/cantidad.py
"""Cuándo un número del mensaje es una cantidad de bolsas."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from typing import Final

from src.domain.asistente.services.dialogo import Lexico, numero_en
from src.domain.asistente.value_objects import (
    MARCADOR_MEDIDA,
    Slots,
    TextoNormalizado,
    raiz,
    sin_tildes,
)

_DESPUES: Final = frozenset({"bolsa", "bolsas", "u", "unidad", "unidades", "uds"})
_ANTES: Final = frozenset(
    {
        *("quiero", "queremos", "quisiera", "quisieramos", "necesito", "necesitamos", "serian"),
        *("son", "pedir", "pedimos", "encargar", "encargo", "cotizar", "cotizame", "cotizanos"),
        *("mandame", "mandanos", "armame", "busco", "buscamos", "llevo", "por", "salen", "sale"),
        "cuestan",
    }
)
# «precio de 500»: el número detrás de «de» es cantidad cuando lo que se pide es un precio.
_PRECIO: Final = frozenset({"precio", "presupuesto", "cotizacion"})
_ARTICULOS: Final = frozenset({"unas", "unos"})


def cantidad_clara(texto: TextoNormalizado, minimo: int) -> bool:
    """Algún número llega al mínimo, va con «bolsas» o «unidades», o se pide o se cotiza."""
    palabras = texto.palabras
    i = 0
    while i < len(palabras):
        valor, consumidas = numero_en(palabras, i)
        fin = i + max(consumidas, 1)
        if valor is not None:
            previas = [p for p in palabras[:i] if p not in _ARTICULOS]
            if (
                valor >= minimo
                or _DESPUES.intersection(palabras[fin : fin + 1])
                or _ANTES.intersection(previas[-1:])
                or (previas[-1:] == ["de"] and _PRECIO.intersection(previas[-2:-1]))
            ):
                return True
        i = fin
    return False


# Con estas en el mensaje, un número suelto es parte de una dirección o un código postal.
_UBICACION: Final = frozenset(
    {"altura", "av", "avda", "avenida", "calle", "cp", "km", "nro", "piso", "postal", "ruta"}
)
# Otras formas de pedir o aproximar que, justo antes, hacen del número una cantidad.
_PIDEN: Final = _ANTES | frozenset(
    {
        *("queria", "queriamos", "comprar", "compro", "interesan", "interesa", "gustaria"),
        *("minimo", "x", "como", "menos", "aprox", "aproximadamente"),
    }
)
# Pares que valen lo mismo: «alrededor de 2000», «pensaba en 2000».
_PARES: Final = frozenset(
    {("alrededor", "de"), ("cerca", "de"), ("pensaba", "en"), ("pensando", "en")}
)
# Fin de frase, sin cortar «1.000».
_FRASES: Final = re.compile(r"[,;:!?\n]+|\.(?=\s|$)")
# Un número que abre el mensaje desde acá es cantidad: «9 de julio» y «25 de mayo» son calles.
_ABRE_DESDE: Final = 100
# Lo que puede acompañar a un número que es la respuesta entera: «unas 1500 por favor».
_RELLENO: Final = frozenset(
    {
        *("hola", "buenas", "buenos", "dias", "tardes", "noches", "gracias", "por", "favor"),
        *("de", "en", "con", "sin", "y", "o", "a", "unas", "unos", "una", "un", "las", "los"),
        *("la", "el", "si", "no", "mas", "menos", "aprox", "aproximadamente", "como", "para"),
        *("que", "ok", "dale", "bueno", "entonces", "seria", "serian", "mejor", "cantidad"),
        MARCADOR_MEDIDA,
    }
)


def con_cantidad_dada(
    slots: Slots, texto: TextoNormalizado, lexico: Lexico, preguntada: bool
) -> Slots:
    """Deja como cantidad solo lo que el mensaje da como tal: junto a «bolsas», «unidades» o
    «mil», pedido o cotizado, solo en el mensaje, o respuesta a la pregunta (`preguntada`)."""
    if slots.cantidad is None:
        return slots
    dadas = _dadas(texto, lexico, preguntada)
    otros = tuple(c for c in slots.conflictos if c != "cantidad")
    if len(dadas) > 1:
        return replace(slots, cantidad=dadas[0], conflictos=(*otros, "cantidad"))
    return replace(slots, cantidad=dadas[0] if dadas else None, conflictos=otros)


def _dadas(texto: TextoNormalizado, lexico: Lexico, preguntada: bool) -> list[int]:
    palabras = texto.palabras
    ubicacion = bool(_UBICACION.intersection(palabras))
    suelto = not ubicacion and (preguntada or _solo_acompanan(palabras, lexico))
    dadas = _elegidas(palabras, suelto)
    if ubicacion:
        return dadas
    for valor in _al_abrir_o_en_su_frase(texto, lexico):
        if valor not in dadas:
            dadas.append(valor)
    return dadas


def _al_abrir_o_en_su_frase(texto: TextoNormalizado, lexico: Lexico) -> Iterator[int]:
    """«2000 para mi negocio» y «me llamo Ana, 2000»."""
    primero = next(_numeros(texto.palabras), None)
    if primero is not None and primero[0] == 0 and primero[2] >= _ABRE_DESDE:
        yield primero[2]
    frases = _FRASES.split(sin_tildes(texto.original.lower()))
    for palabras in (tuple(f.split()) for f in frases[1:]):
        if _solo_acompanan(palabras, lexico):
            yield from (valor for _, _, valor in _numeros(palabras) if valor >= _ABRE_DESDE)


def _solo_acompanan(palabras: tuple[str, ...], lexico: Lexico) -> bool:
    return all(_acompana(palabras, i, lexico) for i in range(len(palabras)))


def _elegidas(palabras: tuple[str, ...], suelto: bool) -> list[int]:
    dadas: list[int] = []
    anterior: int | None = None  # el número previo sin calificar: «entre 1000 y 2000 bolsas»
    for i, fin, valor in _numeros(palabras):
        explicita = _explicita(palabras, i, fin)
        previa = palabras[i - 1] if i else ""
        if explicita and anterior is not None and previa in ("y", "o", "a"):
            dadas.append(anterior)
        if (explicita or (suelto and previa != "al")) and valor not in dadas:
            dadas.append(valor)
        anterior = None if explicita else valor
    return dadas


def _numeros(palabras: tuple[str, ...]) -> Iterator[tuple[int, int, int]]:
    """(inicio, fin, valor) de cada número del mensaje, menos los de «2 colores»."""
    i = 0
    while i < len(palabras):
        valor, consumidas = numero_en(palabras, i)
        fin = i + max(consumidas, 1)
        if valor is not None and valor > 0 and raiz("".join(palabras[fin : fin + 1])) != _COLOR:
            yield i, fin, valor
        i = fin


def _explicita(palabras: tuple[str, ...], i: int, fin: int) -> bool:
    """«2000 bolsas», «2 mil», «dos mil», «quiero 2000», «precio de 2000»."""
    previas = [p for p in palabras[:i] if p not in _ARTICULOS]
    return bool(
        _DESPUES.intersection(palabras[fin : fin + 1])
        or {"mil", "k", "millon", "millones"}.intersection(palabras[i:fin])
        or _PIDEN.intersection(previas[-1:])
        or tuple(previas[-2:]) in _PARES
        or (previas[-1:] == ["de"] and _PRECIO.intersection(previas[-2:-1]))
    )


def _acompana(palabras: tuple[str, ...], i: int, lexico: Lexico) -> bool:
    palabra = palabras[i]
    return (
        palabra in _RELLENO | _DESPUES | _ANTES
        or numero_en(palabras, i)[0] is not None
        or raiz(palabra) == _COLOR
        or lexico.buscar(palabra) is not None
    )


_COLOR: Final = raiz("color")
