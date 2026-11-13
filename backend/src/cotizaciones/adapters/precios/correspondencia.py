"""Correspondencia combinación de bolsa → producto de Xubio (SPEC 09).

El archivo JSON lista las 80 combinaciones del catálogo con su `producto_id` de Xubio. Mientras
`producto_id` sea null, esa combinación no tiene precio y el valor de la cotización queda null.
"""

from __future__ import annotations

import json
from pathlib import Path

from catalogo.valores import Combinacion, Medida, todas_las_combinaciones

RUTA_POR_DEFECTO = Path(__file__).with_name("correspondencia_xubio.json")


class CorrespondenciaInvalida(ValueError):
    """El archivo no cubre exactamente el catálogo o tiene datos mal formados."""


class Correspondencia:
    def __init__(
        self, lista_precio_id: int | None, productos: dict[Combinacion, int | None]
    ) -> None:
        self.lista_precio_id = lista_precio_id
        self._productos = productos

    def producto_id(self, combinacion: Combinacion) -> int | None:
        return self._productos.get(combinacion)


def _entero_o_none(valor: object, campo: str) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise CorrespondenciaInvalida(f"{campo} debe ser un entero positivo o null: {valor!r}")
    return valor


def cargar_correspondencia(ruta: Path = RUTA_POR_DEFECTO) -> Correspondencia:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    productos: dict[Combinacion, int | None] = {}
    for fila in datos.get("productos", []):
        try:
            clave = Combinacion(fila["papel"], fila["manija"], Medida(fila["medida"]), fila["logo"])
        except (KeyError, ValueError) as error:
            raise CorrespondenciaInvalida(f"fila inválida {fila!r}: {error}") from error
        if clave in productos:
            raise CorrespondenciaInvalida(f"combinación repetida: {clave}")
        productos[clave] = _entero_o_none(fila.get("producto_id"), "producto_id")
    faltan = [c for c in todas_las_combinaciones() if c not in productos]
    if faltan:
        raise CorrespondenciaInvalida(f"faltan {len(faltan)} combinaciones del catálogo")
    lista = _entero_o_none(datos.get("lista_precio_id"), "lista_precio_id")
    return Correspondencia(lista, productos)
