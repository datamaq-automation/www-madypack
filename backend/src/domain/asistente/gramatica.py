# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gramática chica de las frases de pedido (SPEC 20): extrae los datos (*slots*) del pedido.

    PEDIDO   → ELEMENTO*
    ELEMENTO → CANT COLOR          colores («a 2 colores», «1 color»)
             | CANT PRODUCTO?      cantidad («500 bolsas», «quinientas»)
             | NEG (MANIJA | LOGO) «sin manija», «sin logo»
             | MEDIDA | PAPEL | MANIJA | LOGO | PRODUCTO | MATERIAL
             | OTRA                cualquier otra palabra: se saltea

Se analiza de izquierda a derecha con un analizador descendente recursivo de un símbolo de
anticipación. Un mismo dato dicho dos veces con valores distintos queda como conflicto: el
diálogo lo repregunta en vez de elegir.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Final

from domain.asistente.lexico import NEGADOS, Lexico, Termino, medida_del_catalogo
from domain.asistente.morfologia import raiz
from domain.asistente.normalizacion import MARCADOR_MEDIDA, TextoNormalizado, numero_en

_COLOR: Final = raiz("color")
_UNIDADES: Final = frozenset({"u", "un", "unidad", "unidades", "uds"})


@dataclass(frozen=True, slots=True)
class Slots:
    cantidad: int | None = None
    medida: str | None = None
    # Medida escrita que no está en el catálogo (texto normalizado, por ejemplo «30 x 40 cm»).
    medida_fuera_de_catalogo: str | None = None
    papel: str | None = None
    manija: str | None = None
    logo: str | None = None
    colores: int | None = None
    conflictos: tuple[str, ...] = ()

    def vacio(self) -> bool:
        return self == Slots()


def extraer(texto: TextoNormalizado, lexico: Lexico) -> Slots:
    return _Analizador(texto, lexico).pedido()


class _Analizador:
    def __init__(self, texto: TextoNormalizado, lexico: Lexico) -> None:
        self._palabras = texto.palabras
        self._medidas = list(texto.medidas)
        self._lexico = lexico
        self._i = 0
        self._slots = Slots()

    def pedido(self) -> Slots:
        while self._i < len(self._palabras):
            self._elemento()
        return self._slots

    def _elemento(self) -> None:
        palabra = self._palabras[self._i]
        valor, consumidas = numero_en(self._palabras, self._i)
        if valor is not None:
            self._i += consumidas
            self._cantidad_o_colores(valor)
        elif palabra == MARCADOR_MEDIDA:
            self._i += 1
            self._medida()
        else:
            self._i += 1
            self._termino(self._lexico.buscar(palabra))

    def _cantidad_o_colores(self, valor: int) -> None:
        siguiente = self._anticipar()
        if raiz(siguiente) == _COLOR:
            self._i += 1
            self._poner("colores", valor)
            return
        if siguiente in _UNIDADES:
            self._i += 1
        if valor > 0:
            self._poner("cantidad", valor)

    def _medida(self) -> None:
        escrita = self._medidas.pop(0)
        del_catalogo = medida_del_catalogo(escrita)
        if del_catalogo is None:
            self._poner("medida_fuera_de_catalogo", escrita.texto())
        else:
            self._poner("medida", del_catalogo)

    def _termino(self, termino: Termino | None) -> None:
        if termino is None or termino.categoria in ("producto", "material"):
            return
        if termino.categoria == "negacion":
            negado = self._lexico.buscar(self._anticipar())
            if negado is not None and negado.categoria in NEGADOS:
                self._i += 1
                self._poner(negado.categoria, NEGADOS[negado.categoria])
            return
        self._poner(termino.categoria, termino.valor)

    def _anticipar(self) -> str:
        return self._palabras[self._i] if self._i < len(self._palabras) else ""

    def _poner(self, campo: str, valor: object) -> None:
        actual = getattr(self._slots, campo)
        if actual is not None and actual != valor and campo not in self._slots.conflictos:
            self._slots = replace(self._slots, conflictos=(*self._slots.conflictos, campo))
        elif actual is None:
            cambios: dict[str, Any] = {campo: valor}
            self._slots = replace(self._slots, **cambios)
