# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/mappers/lista_intercambio.py
"""Lista de intercambio: precios por combinación → lista para xubio-api (modo parcial).

Los precios llegan por código del catálogo (BOLSA-NNN, CARGO-001). El mapeo lo hace la composición,
la única capa que conoce el catálogo de Xubio. Acá se arma la lista y se decide qué queda pendiente.

Modo parcial: un producto sin precio queda fuera de la lista y se informa como pendiente. Con
`solo_completa` la generación falla si queda alguno.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal

from src.domain.compartido.value_objects import Combinacion
from src.domain.precios.events import (
    VERSION_ACTUAL,
    DatosDeLista,
    ListaDeIntercambio,
    construir_lista_intercambio,
)
from src.domain.precios.exceptions import ListaInvalida


def precios_por_codigo(
    precios: Mapping[Combinacion, Decimal | None],
    codigo_de: Callable[[Combinacion], str | None],
) -> dict[str, Decimal | None]:
    """Pasa precios de combinación a código. Una combinación sin código es error, no se omite."""
    salida: dict[str, Decimal | None] = {}
    for combinacion, precio in precios.items():
        codigo = codigo_de(combinacion)
        if codigo is None:
            raise ListaInvalida(f"la combinación {combinacion} no tiene código en Xubio")
        salida[codigo] = precio
    return salida


def generar_lista(
    *,
    lista: DatosDeLista,
    precios: Mapping[str, Decimal | None],
    version_politica: str,
    version_capacidad: str,
    generador_version: str,
    fecha: date,
    solo_completa: bool = False,
    simulado: bool = False,
    version: int = VERSION_ACTUAL,
) -> ListaDeIntercambio:
    """Arma la lista. Con solo_completa, si queda algún pendiente la generación falla."""
    resultado = construir_lista_intercambio(
        lista=lista,
        precios=precios,
        version_politica=version_politica,
        version_capacidad=version_capacidad,
        generador="www-madypack",
        version_generador=generador_version,
        fecha=fecha,
        simulado=simulado,
        version=version,
    )
    if solo_completa and not resultado.completa:
        raise ListaInvalida(f"la lista tiene pendientes: {', '.join(resultado.pendientes)}")
    return resultado
