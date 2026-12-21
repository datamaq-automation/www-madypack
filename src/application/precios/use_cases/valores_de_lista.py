# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caso de uso: lectura y validación de valores vigentes de la lista v2."""

from __future__ import annotations

from datetime import date

from application.precios.mappers.valores_de_lista import (
    CLAVE_IMPRESION as CLAVE_IMPRESION,
)
from application.precios.mappers.valores_de_lista import (
    CLAVE_MANIJAS as CLAVE_MANIJAS,
)
from application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN as CLAVE_MARGEN,
)
from application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN_PISO as CLAVE_MARGEN_PISO,
)
from application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN_TECHO as CLAVE_MARGEN_TECHO,
)
from application.precios.mappers.valores_de_lista import (
    MARGEN_TOPE as MARGEN_TOPE,
)
from application.precios.mappers.valores_de_lista import (
    PREFIJO as PREFIJO,
)
from application.precios.mappers.valores_de_lista import (
    FuenteDeValores as FuenteDeValores,
)
from application.precios.mappers.valores_de_lista import (
    MargenDeLista as MargenDeLista,
)
from application.precios.mappers.valores_de_lista import (
    ValorDeListaInvalido as ValorDeListaInvalido,
)
from application.precios.mappers.valores_de_lista import (
    ValoresDeLista as ValoresDeLista,
)
from application.precios.mappers.valores_de_lista import (
    bases_del_catalogo as bases_del_catalogo,
)
from application.precios.mappers.valores_de_lista import (
    clave_base as clave_base,
)
from application.precios.mappers.valores_de_lista import (
    claves_de_lista as claves_de_lista,
)
from application.precios.mappers.valores_de_lista import (
    leer_valores_de_lista as leer_valores_de_lista,
)
from application.precios.mappers.valores_de_lista import (
    validar_contenido as validar_contenido,
)
from application.precios.mappers.valores_de_lista import (
    version_de_valores as version_de_valores,
)
from domain.compartido.value_objects import Catalogo


class ValoresDeListaUseCase:
    def __init__(self, fuente: FuenteDeValores, catalogo: Catalogo) -> None:
        self._fuente = fuente
        self._catalogo = catalogo

    def execute(self, fecha: date) -> ValoresDeLista:
        return leer_valores_de_lista(self._fuente, fecha, self._catalogo)
