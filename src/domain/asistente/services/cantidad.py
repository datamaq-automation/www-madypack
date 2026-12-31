# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/cantidad.py
"""Cuándo un número del mensaje es, o no es, una cantidad de bolsas."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from typing import Final

from src.domain.asistente.services.dialogo import normalizar, numero_en
from src.domain.asistente.value_objects import Slots, TextoNormalizado, enmascarar, raiz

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


# Un número es la cantidad salvo que algo diga claramente que es otra cosa: repreguntar a quien ya
# la dijo cuesta más que mostrarle al confirmar un número equivocado.

# Con una de estas poco antes, en la misma frase: dirección o código postal.
_UBICACION: Final = frozenset(
    {
        *("altura", "av", "avda", "avenida", "calle", "direccion", "km", "ruta", "kilometro"),
        *("nro", "cp", "postal"),
    }
)
_ALCANCE: Final = 5  # «calle 9 de julio 1200»
# Pegada al número (o con «de», «del») y solo si parece un año.
_FECHA: Final = frozenset(
    {
        *("ano", "desde", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio"),
        *("agosto", "septiembre", "octubre", "noviembre", "diciembre"),
    }
)
_ANOS: Final = range(1900, 2101)
# Pegada al número o con «es»; «bolsas para el celular 2000» es un pedido.
_TELEFONO: Final = frozenset({"tel", "telefono", "cel", "celular"})
# Con una de estas justo después: una medida, un plazo o plata.
_DESPUES_ES_OTRA_COSA: Final = frozenset(
    {
        *("cm", "mm", "metros", "gramos", "gr", "grs", "g", "kg", "kilos", "km", "kilometros"),
        *("dias", "semanas", "meses", "anos", "cuotas", "hs", "horas", "pesos"),
    }
)
# Letra suelta delante: «B 1623». Quedan fuera las que son palabras o signos («a», «x», «y»).
_NO_ES_LETRA_POSTAL: Final = frozenset({"a", "d", "e", "o", "q", "u", "x", "y", "k"})
# Fin de frase, sin cortar «1.000» ni «Av. San Martín».
_FRASES: Final = re.compile(
    r"[,;:!?\n]+|(?<!\bav)(?<!\bavda)(?<!\bcp)(?<!\bnro)(?<!\btel)\.(?=\s|$)", re.IGNORECASE
)
_COLOR: Final = raiz("color")


def sin_numeros_ajenos(slots: Slots, texto: TextoNormalizado) -> Slots:
    """Quita de la cantidad los números que claramente son otra cosa. Sin ninguno así, no cambia."""
    if slots.cantidad is None:
        return slots
    propios: list[int] = []
    ajenos = False
    for frase in _FRASES.split(texto.original):
        palabras = normalizar(enmascarar(frase)).palabras
        for i, fin, valor in _numeros(palabras):
            if _es_otra_cosa(palabras, i, fin, valor):
                ajenos = True
            elif valor not in propios:
                propios.append(valor)
    if not ajenos:
        return slots
    otros = tuple(c for c in slots.conflictos if c != "cantidad")
    conflictos = (*otros, "cantidad") if len(propios) > 1 else otros
    return replace(slots, cantidad=propios[0] if propios else None, conflictos=conflictos)


def _numeros(palabras: tuple[str, ...]) -> Iterator[tuple[int, int, int]]:
    """(inicio, fin, valor) de cada número de la frase, menos los de «2 colores»."""
    i = 0
    while i < len(palabras):
        valor, consumidas = numero_en(palabras, i)
        fin = i + max(consumidas, 1)
        if valor is not None and valor > 0 and raiz("".join(palabras[fin : fin + 1])) != _COLOR:
            yield i, fin, valor
        i = fin


def _es_otra_cosa(palabras: tuple[str, ...], i: int, fin: int, valor: int) -> bool:
    previas = [p for p in palabras[:i] if p not in _ARTICULOS]
    pedido = (
        _DESPUES.intersection(palabras[fin : fin + 1])
        or {"mil", "k", "millon", "millones"}.intersection(palabras[i:fin])
        or _ANTES.intersection(previas[-1:])
    )
    if pedido:  # «2000 bolsas», «2 mil», «quiero 2000»: vale aunque antes haya una calle
        return False
    return bool(
        _senal_antes(palabras[:i], valor)
        or _DESPUES_ES_OTRA_COSA.intersection(palabras[fin : fin + 1])
    )


def _senal_antes(previas: tuple[str, ...], valor: int) -> bool:
    """`previas` van como se escribieron: en «para mayo unas 2000» el mes no está pegado."""
    previa = previas[-1] if previas else ""
    if previa == "al" or _UBICACION.intersection(previas[-_ALCANCE:]):
        return True
    if len(previa) == 1 and previa.isalpha() and previa not in _NO_ES_LETRA_POSTAL:
        return True
    pegadas = [p for p in previas if p not in ("de", "del", "es")]
    pegada = pegadas[-1] if pegadas else ""
    if pegada in _TELEFONO:
        return not {"para", "de"}.intersection(previas[-3:-1])
    return pegada in _FECHA and valor in _ANOS
