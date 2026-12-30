# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/cantidad.py
"""Cuándo un número del mensaje es claramente una cantidad de bolsas."""

from __future__ import annotations

from typing import Final

from src.domain.asistente.services.dialogo import numero_en
from src.domain.asistente.value_objects import TextoNormalizado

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
