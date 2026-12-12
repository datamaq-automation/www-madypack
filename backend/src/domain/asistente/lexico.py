# SPDX-License-Identifier: AGPL-3.0-or-later
"""Léxico del dominio (SPEC 20): palabras del cliente a valores del catálogo.

Los valores salen de `catalogo.value_objects` (fuente de verdad única). Las formas son las palabras
que usa la gente para pedirlos. La búsqueda es por raíz (`morfologia.raiz`), así que alcanza con
una forma por palabra. Si una palabra no aparece, se corrige un error de tipeo contra el léxico:
distancia de edición 1 (2 en palabras de más de 7 letras), con la misma última letra y solo si
el mejor candidato es único.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from domain.asistente.services import PATRON_MEDIDA, leer_medida, raiz
from domain.asistente.value_objects import MedidaEscrita
from domain.catalogo.value_objects import LOGOS, MANIJAS, MEDIDAS, PAPELES, TEXTOS_ANTERIORES

CATEGORIAS: Final = ("producto", "material", "papel", "manija", "logo", "negacion")


@dataclass(frozen=True, slots=True)
class Termino:
    """`valor` es un valor del catálogo para papel, manija y logo; para el resto, la palabra
    canónica («bolsa», «kraft», «sin»)."""

    categoria: str
    valor: str


_MARRON, _BLANCO = PAPELES
_CON_MANIJA, _SIN_MANIJA = MANIJAS
_SIN_LOGO, _CON_LOGO = LOGOS

FORMAS: Final[dict[str, Termino]] = {
    "bolsa": Termino("producto", "bolsa"),
    "kraft": Termino("material", "kraft"),
    "papel": Termino("material", "kraft"),
    "marron": Termino("papel", _MARRON),
    "madera": Termino("papel", _MARRON),
    "natural": Termino("papel", _MARRON),
    "blanco": Termino("papel", _BLANCO),
    "manija": Termino("manija", _CON_MANIJA),
    "asa": Termino("manija", _CON_MANIJA),
    "retorcida": Termino("manija", _CON_MANIJA),
    "cordon": Termino("manija", _CON_MANIJA),
    "logo": Termino("logo", _CON_LOGO),
    "impreso": Termino("logo", _CON_LOGO),
    "impresion": Termino("logo", _CON_LOGO),
    "estampado": Termino("logo", _CON_LOGO),
    "personalizado": Termino("logo", _CON_LOGO),
    "lisa": Termino("logo", _SIN_LOGO),
    "sin": Termino("negacion", "sin"),
}
# Lo que se obtiene negando una categoría («sin manija», «sin logo»).
NEGADOS: Final[dict[str, str]] = {"manija": _SIN_MANIJA, "logo": _SIN_LOGO}


class Lexico:
    def __init__(self, formas: Mapping[str, Termino] = FORMAS) -> None:
        self._por_raiz: dict[str, Termino] = {}
        for forma, termino in formas.items():
            clave = raiz(forma)
            if self._por_raiz.get(clave, termino) != termino:
                raise ValueError(f"dos términos con la misma raíz: {clave!r}")
            self._por_raiz[clave] = termino

    def buscar(self, palabra: str) -> Termino | None:
        """Término de una palabra normalizada, con corrección de tipeo. None si no se conoce."""
        clave = raiz(palabra)
        if clave in self._por_raiz:
            return self._por_raiz[clave]
        if len(palabra) < 4 or not palabra.isalpha():
            return None
        return self._corregir(clave)

    def _corregir(self, clave: str) -> Termino | None:
        """Solo candidatos con la misma última letra: «cordoba» no es «cordon»."""
        tope = 2 if len(clave) > 7 else 1
        distancias = {c: distancia(clave, c) for c in self._por_raiz if c[-1] == clave[-1]}
        if not distancias:
            return None
        mejor = min(distancias.values())
        candidatos = {self._por_raiz[c] for c, d in distancias.items() if d == mejor}
        if mejor > tope or len(candidatos) != 1:
            return None
        return candidatos.pop()


def distancia(a: str, b: str) -> int:
    """Distancia de Damerau-Levenshtein restringida: inserción, borrado, cambio y trasposición
    de dos letras vecinas cuestan 1."""
    previa: list[int] = []
    fila = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        anterior, fila = fila, [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            fila[j] = min(anterior[j] + 1, fila[j - 1] + 1, anterior[j - 1] + costo)
            traspuestas = i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
            if traspuestas:
                fila[j] = min(fila[j], previa[j - 2] + 1)
        previa = anterior
    return fila[-1]


def _dimensiones(texto: str) -> tuple[Decimal, ...]:
    coincidencia = PATRON_MEDIDA.search(texto)
    if coincidencia is None:  # pragma: no cover - el catálogo siempre trae medidas válidas
        raise ValueError(f"medida del catálogo ilegible: {texto!r}")
    return leer_medida(coincidencia).dimensiones


# Dimensiones de cada medida del catálogo (ancho x fuelle x alto), incluidas las «12» anteriores.
_CATALOGO: Final[dict[tuple[Decimal, ...], str]] = {
    **{_dimensiones(t): v for t, v in TEXTOS_ANTERIORES.items()},
    **{_dimensiones(m): m for m in MEDIDAS},
}


def medida_del_catalogo(medida: MedidaEscrita) -> str | None:
    """Medida del catálogo que corresponde a lo escrito, o None si no hay una sola.
    Con tres valores, tienen que coincidir en orden. Con dos, se leen como ancho x alto."""
    if len(medida.dimensiones) == 3:
        return _CATALOGO.get(medida.dimensiones)
    ancho, alto = medida.dimensiones
    encontradas = {m for d, m in _CATALOGO.items() if (d[0], d[2]) == (ancho, alto)}
    return encontradas.pop() if len(encontradas) == 1 else None
