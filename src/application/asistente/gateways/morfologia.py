# SPDX-License-Identifier: AGPL-3.0-or-later
"""Analizador morfológico y semántico explícito en español (#267)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from domain.asistente.services import Lexico, clasificar, extraer, normalizar
from domain.asistente.value_objects import Slots, raiz, sin_tildes

_SUFIJOS_PLURAL: Final = ("ces", "es", "s")
_PREPOSICIONES: Final = frozenset({"a", "con", "de", "del", "en", "para", "por", "sin"})
_ARTICULOS: Final = frozenset({"el", "la", "las", "lo", "los", "un", "una", "unos", "unas"})
_CONJUNCIONES: Final = frozenset({"e", "ni", "o", "pero", "u", "y"})
_VERBOS_PEDIDO: Final = frozenset(
    {"busco", "cotizar", "necesito", "pedir", "preciso", "quiero", "quisiera", "tenes", "tienen"}
)
_LEMAS_ESPECIALES: Final[dict[str, str]] = {
    "bolsas": "bolsa",
    "colores": "color",
    "manijas": "manija",
    "asas": "asa",
    "cordones": "cordon",
    "impresiones": "impresion",
    "impresas": "impreso",
    "impresos": "impreso",
    "blancas": "blanco",
    "blancos": "blanco",
    "marrones": "marron",
    "naturales": "natural",
    "lisas": "lisa",
    "lisos": "lisa",
    "personalizadas": "personalizado",
    "personalizados": "personalizado",
    "unidades": "unidad",
    "envios": "envio",
    "plazos": "plazo",
    "materiales": "material",
}


@dataclass(frozen=True, slots=True)
class TokenMorfologico:
    """Resultado morfológico de una palabra del mensaje."""

    forma: str
    normalizada: str
    lema: str
    raiz: str
    categoria: str
    numero: str
    genero: str
    es_negacion: bool = False


@dataclass(frozen=True, slots=True)
class RolSemantico:
    """Atributo semántico extraído con su papel en el pedido."""

    rol: str
    valor: str


@dataclass(frozen=True, slots=True)
class AnalisisSemantico:
    """Representación semántica intermedia del enunciado."""

    intencion: str
    tokens: tuple[TokenMorfologico, ...]
    roles: tuple[RolSemantico, ...]
    slots: Slots


def lematizar(palabra: str) -> str:
    """Reduce una palabra normalizada a su lema base en español."""
    limpia = sin_tildes(palabra.lower())
    if limpia in _LEMAS_ESPECIALES:
        return _LEMAS_ESPECIALES[limpia]
    if len(limpia) > 4 and limpia.endswith("ces"):
        return limpia[:-3] + "z"
    if len(limpia) > 4 and limpia.endswith("es") and limpia[-3] not in "aeiou":
        return limpia[:-2]
    if len(limpia) > 3 and limpia.endswith("s") and not limpia.endswith(("ss", "is", "us")):
        return limpia[:-1]
    return limpia


def _numero(palabra: str) -> str:
    if len(palabra) > 3 and palabra.endswith("s") and not palabra.endswith(("ss", "is", "us")):
        return "plural"
    return "singular"


def _genero(lema: str, original: str) -> str:
    if original.endswith(("a", "as")):
        return "femenino"
    if original.endswith(("o", "os")):
        return "masculino"
    if lema.endswith("a"):
        return "femenino"
    return "neutro"


def _categoria(limpia: str, lema: str, lexico: Lexico) -> str:
    if limpia.isdigit() or "\u00d7" in limpia:
        return "numeral_o_medida"
    if limpia in ("no", "sin", "ningun", "ninguna"):
        return "negacion"
    if limpia in _PREPOSICIONES:
        return "preposicion"
    if limpia in _ARTICULOS:
        return "determinante"
    if limpia in _CONJUNCIONES:
        return "conjuncion"
    if limpia in _VERBOS_PEDIDO:
        return "verbo"
    termino = lexico.buscar(lema) or lexico.buscar(limpia)
    if termino is not None:
        return f"dominio:{termino.categoria}"
    return "sustantivo_o_otro"


def analizar_morfologia(texto: str, lexico: Lexico | None = None) -> tuple[TokenMorfologico, ...]:
    """Tokeniza y etiqueta morfológicamente cada palabra del mensaje."""
    diccionario = lexico or Lexico()
    norm = normalizar(texto)
    resultado: list[TokenMorfologico] = []
    for palabra in norm.palabras:
        limpia = sin_tildes(palabra)
        lema = lematizar(limpia)
        cat = _categoria(limpia, lema, diccionario)
        resultado.append(
            TokenMorfologico(
                forma=palabra,
                normalizada=limpia,
                lema=lema,
                raiz=raiz(lema),
                categoria=cat,
                numero=_numero(limpia),
                genero=_genero(lema, limpia),
                es_negacion=cat == "negacion",
            )
        )
    return tuple(resultado)


def analizar_semantica(texto: str, lexico: Lexico | None = None) -> AnalisisSemantico:
    """Construye la representación semántica intermedia (`intencion`, `roles`, `slots`)."""
    diccionario = lexico or Lexico()
    norm = normalizar(texto)
    tokens = analizar_morfologia(texto, diccionario)
    slots = extraer(norm, diccionario)
    intencion = clasificar(norm, slots)
    roles: list[RolSemantico] = []
    if slots.cantidad is not None:
        roles.append(RolSemantico("cantidad", str(slots.cantidad)))
    if slots.medida is not None:
        roles.append(RolSemantico("medida", slots.medida))
    if slots.papel is not None:
        roles.append(RolSemantico("papel", slots.papel))
    if slots.manija is not None:
        roles.append(RolSemantico("manija", slots.manija))
    if slots.logo is not None:
        roles.append(RolSemantico("logo", slots.logo))
    if slots.colores is not None:
        roles.append(RolSemantico("colores", str(slots.colores)))
    return AnalisisSemantico(
        intencion=intencion,
        tokens=tokens,
        roles=tuple(roles),
        slots=slots,
    )
