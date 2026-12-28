# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/precios/correspondencia.py
"""Correspondencia combinación de bolsa → código de producto de Xubio (SPEC 09).

Clave: el `codigo` del producto (`BOLSA-001` a `BOLSA-088`), igual que en xubio-api
(docs/SIMULACION-PRECIOS.md §5). El `producto_id` numérico es informativo: el de la copia es
simulado y no coincide con Xubio real. `lista_precio_id` es la lista que sirve xubio-api.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.domain.compartido.value_objects import Catalogo, Combinacion

RUTA_POR_DEFECTO = Path(__file__).with_name("correspondencia_xubio.json")
PATRON_CODIGO = re.compile(r"^BOLSA-\d{3}$")


class CorrespondenciaInvalida(ValueError):
    """El archivo no cubre exactamente el catálogo o tiene datos mal formados."""


class CorrespondenciaGateway:
    def __init__(
        self,
        lista_precio_id: int | None,
        codigos: dict[Combinacion, str],
        productos: dict[Combinacion, int | None] | None = None,
        skus: dict[Combinacion, str] | None = None,
    ) -> None:
        self.lista_precio_id = lista_precio_id
        self._codigos = codigos
        self._productos = productos or {}
        self._skus = skus or {}

    def codigo(self, combinacion: Combinacion) -> str | None:
        return self._codigos.get(combinacion)

    def sku(self, combinacion: Combinacion) -> str | None:
        """SKU propio de la combinación (la clave con la que se busca el precio)."""
        return self._skus.get(combinacion)

    def producto_id(self, combinacion: Combinacion) -> int | None:
        """Informativo: no se usa para buscar precios."""
        return self._productos.get(combinacion)


def _entero_o_none(valor: object, campo: str) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise CorrespondenciaInvalida(f"{campo} debe ser un entero positivo o null: {valor!r}")
    return valor


def cargar_correspondencia(
    catalogo: Catalogo, ruta: Path = RUTA_POR_DEFECTO
) -> CorrespondenciaGateway:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    codigos: dict[Combinacion, str] = {}
    productos: dict[Combinacion, int | None] = {}
    skus: dict[Combinacion, str] = {}
    vistos: set[str] = set()
    for fila in datos.get("productos", []):
        try:
            clave = catalogo.combinacion(
                fila["papel"], fila["manija"], fila["medida"], fila["logo"]
            )
        except (KeyError, ValueError) as error:
            raise CorrespondenciaInvalida(f"fila inválida {fila!r}: {error}") from error
        if clave in codigos:
            raise CorrespondenciaInvalida(f"combinación repetida: {clave}")
        codigo = fila.get("codigo")
        if not isinstance(codigo, str) or not PATRON_CODIGO.match(codigo):
            raise CorrespondenciaInvalida(f"codigo inválido en {clave}: se espera BOLSA-NNN")
        if codigo in vistos:
            raise CorrespondenciaInvalida(f"codigo repetido: {codigo}")
        vistos.add(codigo)
        codigos[clave] = codigo
        productos[clave] = _entero_o_none(fila.get("producto_id"), "producto_id")
        if isinstance(fila.get("sku"), str):
            skus[clave] = fila["sku"]
    faltan = [c for c in catalogo.combinaciones() if c not in codigos]
    if faltan:
        raise CorrespondenciaInvalida(f"faltan {len(faltan)} combinaciones del catálogo")
    lista = _entero_o_none(datos.get("lista_precio_id"), "lista_precio_id")
    return CorrespondenciaGateway(lista, codigos, productos, skus)
