# SPDX-License-Identifier: AGPL-3.0-or-later
"""Intención del mensaje por reglas (SPEC 20): modelo booleano de palabras clave.

Cada intención es una disyunción de cláusulas, y cada cláusula una conjunción de raíces: la
intención se activa si todas las raíces de alguna cláusula aparecen en el mensaje. Las
intenciones se prueban en orden de prioridad: gana la primera que se activa. Si el mensaje trae
datos de un pedido (slots), es «cotizar» salvo que pida una persona.
"""

from __future__ import annotations

from typing import Final

from domain.asistente.gramatica import Slots
from domain.asistente.morfologia import raiz
from domain.asistente.normalizacion import TextoNormalizado

INTENCIONES: Final = (
    "persona",
    "pedido_minimo",
    "plazos",
    "envios",
    "cotizar",
    "materiales",
    "otro",
)


def _clausulas(*grupos: str) -> tuple[frozenset[str], ...]:
    """Cada grupo es una cláusula: palabras separadas por espacios, todas obligatorias."""
    return tuple(frozenset(raiz(p) for p in grupo.split()) for grupo in grupos)


_REGLAS: Final[dict[str, tuple[frozenset[str], ...]]] = {
    "persona": _clausulas(
        "persona", "humano", "asesor", "vendedor", "llamar", "llamame", "hablar alguien"
    ),
    "pedido_minimo": _clausulas("minimo", "cuantas menos", "pocas", "cantidad chica"),
    "plazos": _clausulas("plazo", "demora", "tardan", "cuando entregan", "urgente", "dias"),
    "envios": _clausulas("envio", "envian", "enviar", "mandan", "domicilio", "flete", "retirar"),
    "cotizar": _clausulas("precio", "cotizar", "cotizacion", "presupuesto", "cuesta", "sale"),
    "materiales": _clausulas("material", "gramaje", "gramos", "reciclado", "resistente", "papel"),
}


def clasificar(texto: TextoNormalizado, slots: Slots) -> str:
    raices = {raiz(p) for p in texto.palabras}
    activas = [i for i, reglas in _REGLAS.items() if any(c <= raices for c in reglas)]
    if "persona" in activas:
        return "persona"
    if not slots.vacio():
        return "cotizar"
    return activas[0] if activas else "otro"
